require 'scout-ai'

endpoint = :gepeto
doctor = LLM.agent endpoint: endpoint

doctor.start_chat.system <<-EOF
You are an AI agent simulating a doctor
EOF
doctor.start_chat.file Scout.data.AHEAD["DOCTOR.md"]

sss 3
Scout.patients.glob_names.each do |file|
  name = file.sub ".json", ''
  patient = LLM.agent endpoint: endpoint
  patient.start_chat.system <<-EOF
You are an AI agent simulating a patient
  EOF
  patient.start_chat.file Scout.data.AHEAD["PATIENT.md"]
  patient.start_chat.file Scout.patients[file]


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

  Scout.simulations[name + '.report'].find(:lib).write report
  Scout.simulations[name + '.transcript'].find(:lib).write transcript * "\n"
end
