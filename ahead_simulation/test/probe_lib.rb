require 'json'
require 'fileutils'

# ────────────────────────────────────────────────────────────────────────
# Shared pieces for the cheap probes: probe_empty.rb, probe_abort.rb and
# probe_report.rb.
#
# probe_handoff.rb costs one whole interview (~20 model calls) per sample, and
# of those 20 calls only one is the report. These three probes each isolate a
# single failure and pay for that one alone, so a batch large enough to be
# significant fits in minutes instead of hours.
# ────────────────────────────────────────────────────────────────────────

module Probe

  # ── what a broken answer looks like ───────────────────────────────────
  #
  # When the model returns an assistant message with empty content and no tool
  # call, the ollama backend drops it (backends/ollama.rb:70). The response list
  # is then left holding nothing but scout-ai's bookkeeping message, and
  # `Chat.purge(output).last['content']` (default.rb:568) takes the last message
  # without checking whose it is - so the meta line comes back as if the patient
  # had said it, and hand_off_to_patient passes it to the doctor.
  #
  # The whole string is matched, not a leading `timestamp=`: meta is serialized
  # as `key=value` pairs (chat/process/meta.rb:81) and carries whatever keys
  # update_meta filled in. The timestamp is only the key we always set. No
  # patient ever answers in nothing but key=value pairs.
  META_ANSWER = /\A(?:[a-z_]\w*=(?:"(?:[^"\\]|\\.)*"|\S*)\s*)+\z/i

  def self.empty_answer?(answer)
    text = answer.to_s.strip
    text.empty? || !!(text =~ META_ANSWER)
  end

  # ── what a well-formed report looks like ──────────────────────────────
  #
  # Same definition as test/check_interviews.py: a table row whose first column
  # is a questionnaire dimension or a Bn code. Permissive on purpose - bold
  # optional, any score format. Kept in sync with the Python side by hand.
  NAMES = 'consequences|timeline|personal[ _]control|treatment[ _]control|' \
          'identity|concern|coherence|emotional'
  HAS_TABLE = /^\|\s*\*{0,2}\s*(?:B[1-9]\b|(?:#{NAMES})\s*\*{0,2}\s*\|)/i

  def self.report_ok?(report)
    !!(report.to_s =~ HAS_TABLE)
  end

  # ── how many samples ──────────────────────────────────────────────────
  #
  # PROBE_N, not N: run_arms.sh takes its own N from $2, and the probes re-enter
  # through it, so an exported N arrives here as the word "bash". The first
  # batch run this way reported "0 samples" and a table of 0/0 without
  # complaining, so anything unusable now aborts instead.
  def self.samples_requested(default)
    value = ENV['PROBE_N'].to_s.strip
    return default if value.empty?
    Run.abort! "PROBE_N is not a positive integer: #{value.inspect}" unless value =~ /\A[1-9][0-9]*\z/
    value.to_i
  end

  # ── knowing when to stop ──────────────────────────────────────────────
  #
  # A sample that raises is recorded and the batch goes on: one bad sample must
  # not cost the other 149. But a server that has died answers nothing ever
  # again, and the first long batch spent its last 49 samples finding that out -
  # ollama went away at 13:46 and the probe kept asking until 150.
  #
  # A run of consecutive errors is a dead endpoint, not bad luck. Stop, and say
  # so: everything sampled so far is already on disk.
  MAX_CONSECUTIVE_ERRORS = 5

  class ErrorGuard
    def initialize(limit = MAX_CONSECUTIVE_ERRORS)
      @limit  = limit
      @streak = 0
    end

    def check!(error)
      return @streak = 0 if error.nil?

      @streak += 1
      return if @streak < @limit

      Run.abort! "#{@streak} consecutive errors, the endpoint is gone - stopping " \
                 "with the samples taken so far. Last error: #{error}"
    end
  end

  # ── keeping repetitions independent ───────────────────────────────────
  #
  # scout-ai persists every call (ask.rb, persist: true by default). Repeating a
  # sample with the same prompt replays the stored answer, so without this every
  # repetition would be identical and the batch would measure nothing. Same
  # reason run_arms.sh wipes it between runs.
  def self.clear_cache
    FileUtils.rm_f Dir.glob(File.expand_path("~/.scout/var/cache/ask/LLM_ask:#{ENDPOINT}:*"))
  end

  # ── a patient that costs nothing ──────────────────────────────────────
  #
  # Replaces the patient agent with a canned reply, so a sample costs only the
  # doctor's own calls. It also takes the patient's variability out of the
  # measurement, which is what makes these probes about the doctor alone.
  #
  # `delegate` accepts a block, so no monkey-patching is needed; the agent
  # argument is only used by the default block, hence nil. Reaching call number
  # `max_calls` throws instead of answering: the probe has seen what it came for
  # and every further model call would be wasted.
  #
  # The stub keeps the count itself because the throw unwinds before Agent#chat
  # concatenates the response, so after a throw the agent's own chat holds no
  # record of the calls that were served.
  DELEGATE_DESCRIPTION = 'Ask this patient questions'.freeze

  class PatientStub
    attr_reader :calls

    def initialize(agent, answer, max_calls)
      @calls = 0
      stub = self

      agent.delegate nil, :patient, DELEGATE_DESCRIPTION do |_name, _parameters|
        stub.record_call
        throw :probe_done, :tool_called if stub.calls >= max_calls
        answer
      end
    end

    def record_call
      @calls += 1
    end

    def reset
      @calls = 0
    end
  end

  def self.stub_patient(agent, answer, max_calls)
    PatientStub.new agent, answer, max_calls
  end

  # ── transcripts ───────────────────────────────────────────────────────
  #
  # Parses the `.transcript` files written by run_simulation.rb back into turns.
  def self.parse_transcript(text)
    parts = text.split(/^(Doctor|Patient):\s*$/)
    parts.shift # whatever precedes the first speaker
    parts.each_slice(2).collect do |who, said|
      [who.to_s.downcase.to_sym, said.to_s.strip]
    end.reject { |_who, said| said.empty? }
  end

  def self.transcript_stats(file)
    turns = parse_transcript File.read(file)
    exchanges = turns.count { |who, _said| who == :doctor }
    holes     = turns.count { |who, said| who == :patient && empty_answer?(said) }
    [exchanges, holes]
  end

  # ── recording ─────────────────────────────────────────────────────────
  #
  # Written and flushed sample by sample: yesterday's batch died mid-run and
  # took its numbers with it. A killed probe keeps everything up to the sample
  # it was on.
  class Samples
    def initialize(path, columns)
      @columns = columns.collect(&:to_sym)
      @io = File.open(path, 'w')
      @io.sync = true
      @io.puts @columns * ','
    end

    def add(row)
      @io.puts @columns.collect { |column| Probe.csv_value row[column] } * ','
    end
  end

  def self.csv_value(value)
    '"' + value.to_s.gsub(/\s+/, ' ').strip.gsub('"', '""') + '"'
  end

  def self.head(text, length = 120)
    text.to_s.gsub(/\s+/, ' ').strip[0, length]
  end

  # ── summaries ─────────────────────────────────────────────────────────
  #
  # Rates only, with the counts they came from: n is small enough here that a
  # bare percentage would be misleading.
  def self.summarize(title, groups)
    puts
    puts "════ #{title} ════"
    groups.each do |label, (hits, total)|
      rate = total.zero? ? 0 : 100.0 * hits / total
      puts format('  %-24s %3d/%-3d  %5.1f%%', label, hits, total, rate)
    end
  end
end
