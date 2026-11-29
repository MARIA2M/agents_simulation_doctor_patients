require 'scout-ai'

ENV['RUNS_DIR'] ||= File.join(__dir__, 'probe_runs', 'abort')
require_relative '../run_config'
require_relative '../ollama_fixes'
require_relative 'probe_lib'

# ────────────────────────────────────────────────────────────────────────
# TEST B - does the doctor keep calling the tool at turn 2?
#
# An interview aborts when the doctor answers in prose instead of calling
# hand_off_to_patient: chain_tools (default.rb:349) continues only while the
# last message is a tool result, so the chat ends there and the prose is written
# as the report.
#
# In runs_local all 26 aborted interviews had 0 or 1 exchanges (min=0, median=1,
# max=1). None aborted later. So letting the interview run its ten turns buys
# nothing: by turn 2 the outcome is already decided. This probe stops there.
#
# Two model calls per sample instead of ~20, which is what makes a batch large
# enough to settle the user/system question affordable - 50% vs 33% on n=20 and
# n=30 gave p=0.26 yesterday, and separating those rates needs about n=100 per
# arm.
#
#   PROBE_N=50 bundle exec ruby test/probe_abort.rb
#   CONDITION=system PROBE_N=50 bundle exec ruby test/probe_abort.rb
#   CANNED=empty PROBE_N=50 bundle exec ruby test/probe_abort.rb
#
# The patient is canned (see Probe.stub_patient), so this measures the doctor
# alone: no patient agent runs, and the empty-answer bug cannot contaminate it.
# ────────────────────────────────────────────────────────────────────────

Log.severity = 3

N         = Probe.samples_requested 50
CONDITION = ENV['CONDITION'] || 'user'

SYSTEM = <<-EOF
You are an AI agent simulating a doctor
EOF

# Verbatim from run_simulation.rb:28-33.
INSTRUCTION = <<-EOF
Converse with the patient using the hand_off_to_patient tool to ask a question.
Go back and forth this way like in a real session.

Remember to write a report at the end that includes an inference to the questionaire questions
EOF

# A first patient answer taken from runs_local. Fixed across samples: the doctor
# must decide what to do next from identical input every time.
NORMAL = <<-EOF.strip
Honestly, I'm just exhausted. The fatigue has been getting worse lately, even
though I'm supposed to be doing better. The joint aches are terrible in the
mornings and it takes me forever to get dressed. I'm just letting the pills do
the work while I wait to see what happens next.
EOF

# CANNED=empty feeds the doctor exactly what the empty-answer bug feeds it in
# production: scout-ai's meta line in place of the patient's words.
#
# This is the controlled half of the comparison the first batch left open. With
# NORMAL the doctor aborted at turn 2 in 4 of 50 samples (8%), against 26% in
# runs_local and 33% in probe_handoff (Fisher p=0.009 and p=0.006). The stimulus
# there was a single fixed answer, so 'clean patient' and 'this particular
# answer' were confounded. Running the same probe with the two answers settles
# it: if the aborts jump under `empty`, the corrupted turn is what drives them.
CANNED = case ENV['CANNED']
         when nil, '', 'normal' then NORMAL
         when 'empty'           then "timestamp=#{Time.now.utc.iso8601(3)}"
         else ENV['CANNED']
         end
PATIENT_ANSWER = ENV['CANNED'].to_s.empty? ? 'normal' : ENV['CANNED']

Run.log "abort probe: condition #{CONDITION}, patient answer #{PATIENT_ANSWER}, #{N} samples"

doctor = Run.agent
doctor.start_chat.system(CONDITION == 'user' ? SYSTEM : SYSTEM + "\n" + INSTRUCTION)
doctor.start_chat.file File.join(BASE, 'DOCTOR.md')

# Throw on call 2: by then the doctor has answered the patient with another tool
# call, which is all this probe needs to know.
stub = Probe.stub_patient doctor, CANNED, 2

samples = Probe::Samples.new File.join(OUTDIR, 'samples.csv'),
                             %w(condition patient_answer sample outcome tool_calls error chars answer)
guard = Probe::ErrorGuard.new
aborted = 0
never_started = 0
errors = 0

N.times do |i|
  Probe.clear_cache
  stub.reset

  doctor.start
  doctor.user INSTRUCTION unless CONDITION == 'system'

  result, error = begin
                    [(catch(:probe_done) { doctor.chat }), nil]
                  rescue Exception => e
                    [nil, "#{e.class}: #{e.message}"]
                  end

  calls = stub.calls

  outcome = if error
              'error'
            elsif result == :tool_called
              'continued'          # called the tool again - a real interview
            elsif calls.zero?
              'never_started'      # answered the instruction, never asked anything
            else
              'aborted'            # answered the patient in prose - chat over
            end

  aborted       += 1 if outcome == 'aborted'
  never_started += 1 if outcome == 'never_started'
  errors        += 1 if outcome == 'error'

  answer = result == :tool_called ? nil : result

  samples.add condition: CONDITION, patient_answer: PATIENT_ANSWER,
              sample: i + 1, outcome: outcome,
              tool_calls: calls, error: error,
              chars: answer.to_s.strip.length, answer: Probe.head(answer)

  Run.log "#{CONDITION} #{i + 1}/#{N} #{outcome}"
  guard.check! error
end

Probe.summarize "condition #{CONDITION}, patient answer #{PATIENT_ANSWER}",
                'aborted at turn 2' => [aborted, N],
                'never started'     => [never_started, N],
                'errors'            => [errors, N]
puts
puts "samples -> #{File.join(OUTDIR, 'samples.csv')}"
puts
puts <<-EOF
Compare against the other condition measured in THIS batch, not against the
historical 26% - same server, same load, same weights.
EOF
