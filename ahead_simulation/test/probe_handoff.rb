require 'scout-ai'

# Keep probe runs out of the real run directories.
ENV['RUNS_DIR'] ||= File.join(__dir__, 'probe_runs')
require_relative '../run_config'
require_relative '../ollama_fixes'

# run_simulation.rb with one thing changed: where the delegation instruction
# goes. 26% of local interviews end at turn 2, with the doctor answering in
# prose instead of calling hand_off_to_patient; DOCTOR.md arrives as a user
# message too (files.rb:79-81), so the two instructions compete as equals.
#
#   user    instruction as a user message, after DOCTOR.md   (what runs today)
#   system  instruction appended to the system message
#   both    in both places
#
# One run of the ten interviews, like run_simulation.rb. Repetitions are driven
# by probe_handoff.sh, which wipes the response cache between them.

Log.severity = 3

CONDITION = ENV['CONDITION'] || 'user'

SYSTEM = <<-EOF
You are an AI agent simulating a doctor
EOF

INSTRUCTION = <<-EOF
Converse with the patient using the hand_off_to_patient tool to ask a question.
Go back and forth this way like in a real session.

Remember to write a report at the end that includes an inference to the questionaire questions
EOF

Run.log "condition #{CONDITION}"

doctor = Run.agent
doctor.start_chat.system(CONDITION == 'user' ? SYSTEM : SYSTEM + "\n" + INSTRUCTION)
doctor.start_chat.file File.join(BASE, 'DOCTOR.md')

Dir.glob(File.join(BASE, 'patients', '*.json')).sort.each do |file|
  name = File.basename file, '.json'

  patient = Run.agent
  patient.start_chat.system <<-EOF
You are an AI agent simulating a patient
  EOF
  patient.start_chat.file File.join(BASE, 'PATIENT.md')
  patient.start_chat.file file

  doctor.start
  doctor.user INSTRUCTION unless CONDITION == 'system'

  doctor.delegate patient, :patient, <<-EOF
Ask this patient questions
  EOF

  report = doctor.chat

  transcript = doctor.current_chat.collect do |info|
    role, json = info.values_at 'role', 'content'
    case info[:role].to_sym
    when :function_call
      content = JSON.parse json
      <<-EOF
Doctor:

#{content['arguments']['message']}

      EOF
    when :function_call_output
      content = JSON.parse json
      <<-EOF
Patient:

#{content['content']}
      EOF

    else
      next
    end
  end.compact

  File.write File.join(OUTDIR, name + '.report'), report
  File.write File.join(OUTDIR, name + '.transcript'), transcript * "\n"

  Run.log "#{name} done"
end

Run.log "finished -> #{OUTDIR}"
