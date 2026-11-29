require 'scout-ai'
require_relative 'run_config'
require_relative 'ollama_fixes'

# Instrumented ruby_version/simulation.rb: same interviews, run into a per-run
# directory at a pinned temperature. See run_config.rb for the environment it
# reads.

Log.severity = 3

doctor = Run.agent
doctor.start_chat.system <<-EOF
You are an AI agent simulating a doctor
EOF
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
  doctor.user <<-EOF
Converse with the patient using the hand_off_to_patient tool to ask a question.
Go back and forth this way like in a real session.

Remember to write a report at the end that includes an inference to the questionaire questions
  EOF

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
