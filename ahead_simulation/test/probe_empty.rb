require 'scout-ai'

ENV['RUNS_DIR'] ||= File.join(__dir__, 'probe_runs', 'empty')
require_relative '../run_config'
require_relative '../ollama_fixes'
require_relative 'probe_lib'

# ────────────────────────────────────────────────────────────────────────
# TEST C - how often does the patient come back empty?
#
# 141 of the 735 patient turns in runs_local (19%, spread over 46 of the 100
# interviews) are not the patient speaking but scout-ai's meta line leaking
# through as the answer - see Probe::META_ANSWER for the mechanism. This is the
# cheapest thing to measure and the first thing to know: if the rate is high,
# every other measurement in the study is taken on corrupted interviews.
#
# One model call per sample. No doctor, no interview, no report: the same fixed
# question is put to a fresh patient chat N times, and the answers are counted.
#
#   PROBE_N=20 PATIENTS="CLL-001 HIV-001" bundle exec ruby test/probe_empty.rb
#
# Driven by test/probe_quick.sh, which supplies the environment.
# ────────────────────────────────────────────────────────────────────────

Log.severity = 3

N        = Probe.samples_requested 20
PATIENTS = (ENV['PATIENTS'] || 'CLL-001 HIV-001').split

# A doctor turn taken from runs_local, so the patient is answering the kind of
# question it actually gets. Fixed across samples: the point is to vary nothing
# but the model's own sampling.
QUESTION = <<-EOF.strip
Thank you for sharing that with me. It sounds like you've been carrying a lot.
Can you tell me what this illness feels like to you day to day, and how it has
been affecting the things you need to do?
EOF

Run.log "empty-answer probe: #{N} samples x #{PATIENTS.length} patients"

samples = Probe::Samples.new File.join(OUTDIR, 'samples.csv'),
                             %w(patient sample empty error chars answer)
counts = {}
guard = Probe::ErrorGuard.new

PATIENTS.each do |name|
  file = File.join(BASE, 'patients', name + '.json')
  Run.abort! "no such patient: #{file}" unless File.exist?(file)

  patient = Run.agent
  patient.start_chat.system <<-EOF
You are an AI agent simulating a patient
  EOF
  patient.start_chat.file File.join(BASE, 'PATIENT.md')
  patient.start_chat.file file

  empty = 0

  N.times do |i|
    Probe.clear_cache

    answer, error = begin
                      patient.start
                      patient.user QUESTION
                      [patient.chat, nil]
                    rescue Exception => e
                      # A sample that raises is not a sample that was empty, and
                      # it must not take the batch down with it - that is how
                      # yesterday's run lost its last two conditions.
                      [nil, "#{e.class}: #{e.message}"]
                    end

    is_empty = error.nil? && Probe.empty_answer?(answer)
    empty += 1 if is_empty

    samples.add patient: name, sample: i + 1, empty: is_empty, error: error,
                chars: answer.to_s.strip.length, answer: Probe.head(answer)

    Run.log "#{name} #{i + 1}/#{N} #{error ? 'ERROR' : (is_empty ? 'EMPTY' : 'ok')}"
    guard.check! error
  end

  counts[name] = [empty, N]
end

Probe.summarize 'empty patient answers', counts
puts
puts "samples -> #{File.join(OUTDIR, 'samples.csv')}"
