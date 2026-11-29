require 'scout-ai'

ENV['RUNS_DIR'] ||= File.join(__dir__, 'probe_runs', 'report')
require_relative '../run_config'
require_relative '../ollama_fixes'
require_relative 'probe_lib'

# ────────────────────────────────────────────────────────────────────────
# TEST A - given a finished interview, how often is the report well formed?
#
# The report is the last step of the interview, so probe_handoff.rb pays for ~20
# model calls to obtain one sample of it. But the interview does not need to be
# generated again: runs_local already holds 74 complete conversations. This
# probe replays a saved transcript into the doctor's chat and asks only for the
# report - one call per sample.
#
# Holding the conversation fixed is the point: every repetition sees exactly the
# same interview, so any variation belongs to the report step and nothing else.
# Three transcripts are picked by default (see pick_transcripts) to separate the
# two candidate explanations we have for the malformed reports:
#
#   short   a brief interview            - the baseline
#   long    the longest interview        - is the report truncated by length?
#   holed   the most empty patient turns - do the timestamp= holes break it?
#
#   PROBE_N=10 bundle exec ruby test/probe_report.rb
#   SOURCE=runs_local TRANSCRIPTS="runs_local/run_02/CLL-001.transcript" ...
#
# CAVEAT, and it belongs in any write-up: the real chat stores the interview as
# function_call / function_call_output pairs, while the replay uses plain
# assistant / user messages. The content is the same, the encoding is not, so
# the absolute rate here is not interchangeable with the pipeline's. What it is
# good for is comparing report attempts against each other under a conversation
# that does not move.
# ────────────────────────────────────────────────────────────────────────

Log.severity = 3

N      = Probe.samples_requested 10
SOURCE = ENV['SOURCE'] || File.join(BASE, 'runs_local')

SYSTEM = <<-EOF
You are an AI agent simulating a doctor
EOF

# Verbatim from run_simulation.rb:28-33.
INSTRUCTION = <<-EOF
Converse with the patient using the hand_off_to_patient tool to ask a question.
Go back and forth this way like in a real session.

Remember to write a report at the end that includes an inference to the questionaire questions
EOF

# One short, one long, one full of holes. Interviews with fewer than three
# exchanges are skipped: those are the aborted ones, they never reached a report
# and belong to probe_abort.rb.
def pick_transcripts(source)
  candidates = Dir.glob(File.join(source, 'run_*', '*.transcript')).sort.collect do |file|
    exchanges, holes = Probe.transcript_stats file
    { file: file, exchanges: exchanges, holes: holes }
  end.select { |info| info[:exchanges] >= 3 }

  Run.abort! "no usable transcripts under #{source}" if candidates.empty?

  [['short', candidates.min_by { |info| info[:exchanges] }],
   ['long',  candidates.max_by { |info| info[:exchanges] }],
   ['holed', candidates.max_by { |info| info[:holes] }]
  ].uniq { |_label, info| info[:file] }
end

selection = if ENV['TRANSCRIPTS']
              ENV['TRANSCRIPTS'].split.collect do |file|
                exchanges, holes = Probe.transcript_stats file
                [File.basename(file, '.transcript'),
                 { file: file, exchanges: exchanges, holes: holes }]
              end
            else
              pick_transcripts SOURCE
            end

samples = Probe::Samples.new File.join(OUTDIR, 'samples.csv'),
                            %w(transcript label exchanges holes sample outcome error chars report)
counts = {}
guard = Probe::ErrorGuard.new

selection.each do |label, info|
  turns = Probe.parse_transcript File.read(info[:file])
  Run.log "#{label}: #{info[:file]} (#{info[:exchanges]} exchanges, #{info[:holes]} holes)"

  malformed = 0

  N.times do |i|
    Probe.clear_cache

    doctor = Run.agent
    doctor.start_chat.system SYSTEM
    doctor.start_chat.file File.join(BASE, 'DOCTOR.md')

    # The tool stays registered, as it is in production: the doctor writes the
    # report by choosing not to call it. A stub that throws on the first call
    # records that choice as 'continued' instead of paying for another turn.
    stub = Probe.stub_patient doctor, '', 1

    doctor.start
    doctor.user INSTRUCTION
    turns.each do |who, said|
      who == :doctor ? doctor.assistant(said) : doctor.user(said)
    end

    report, error = begin
                      [(catch(:probe_done) { doctor.chat }), nil]
                    rescue Exception => e
                      [nil, "#{e.class}: #{e.message}"]
                    end

    outcome = if error
                'error'
              elsif report == :tool_called
                'continued'   # kept interviewing instead of writing the report
              elsif Probe.empty_answer?(report)
                'empty'       # the meta line again, this time as the report
              elsif Probe.report_ok?(report)
                'ok'
              else
                'no_table'
              end

    malformed += 1 unless outcome == 'ok'

    # Kept on disk: a rate is not enough to see whether a report was cut short,
    # wandered off, or came back conversational.
    if report.is_a?(String) && !report.empty?
      File.write File.join(OUTDIR, "#{label}-#{format('%02d', i + 1)}.report"), report
    end

    samples.add transcript: File.basename(info[:file]), label: label,
                exchanges: info[:exchanges], holes: info[:holes],
                sample: i + 1, outcome: outcome, error: error,
                chars: report.is_a?(String) ? report.strip.length : 0,
                report: report.is_a?(String) ? Probe.head(report) : nil

    Run.log "#{label} #{i + 1}/#{N} #{outcome}"
    guard.check! error
  end

  counts["#{label} (#{info[:exchanges]}ex, #{info[:holes]}h)"] = [malformed, N]
end

Probe.summarize 'reports NOT well formed', counts
puts
puts "samples -> #{File.join(OUTDIR, 'samples.csv')}"
puts "reports -> #{OUTDIR}/<label>-NN.report"
