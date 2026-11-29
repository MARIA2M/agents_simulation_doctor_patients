# Fixes for scout-ai's ollama backend, used by ENDPOINT=local. The openwebui
# backend that serves gepeto never reaches this code.
#
# Required explicitly because backends load lazily: without it scout-ai would
# load ollama.rb afterwards and overwrite these definitions.
require 'scout/llm/backends/ollama'

module LLM
  # The shipped update_meta is empty, so it returns nil and the default logging
  # path then writes into it. Token accounting is lost for the local arm; the
  # endpoint, model and settings are in manifest.json regardless.
  module OLlamaMethods
    def update_meta(response, current_meta = nil)
      IndiferentHash.setup(current_meta || {})
    end
  end

  # scout-ai sends sampling parameters at the top level of the body and as
  # strings. Ollama reads them from "options", numeric, and silently ignores
  # anything else - so the server ran at its own temperature while the manifest
  # claimed ours.
  #
  # A separate module, prepended ahead of OLlamaMethods, so that `query` wraps
  # its implementation instead of replacing it.
  module OllamaOptionsFix
    INTEGER_OPTIONS = %w(seed top_k num_ctx num_predict)
    FLOAT_OPTIONS   = %w(temperature top_p repeat_penalty min_p presence_penalty frequency_penalty)

    MAX_ATTEMPTS = 5

    def query(client, messages, tools = [], parameters = {})
      parameters = nest_sampling_options parameters

      attempts = 0
      begin
        attempts += 1
        super client, messages, tools, parameters
      rescue Ollama::Errors::RequestError, Faraday::ServerError => e
        # Ollama 0.32.9 answers HTTP 500 now and then on a body that succeeds
        # when replayed with curl, while its prompt cache juggles the doctor and
        # patient conversations - they share a slot and share a long prefix.
        raise e if attempts >= MAX_ATTEMPTS
        Run.log "ollama #{e.class} - retry #{attempts}/#{MAX_ATTEMPTS - 1} in #{attempts * 2}s"
        sleep attempts * 2
        retry
      rescue Exception => e
        dump_failure e, parameters, messages
        raise e
      end
    end

    def nest_sampling_options(parameters)
      parameters = parameters.dup
      options    = (parameters['options'] || parameters[:options] || {}).dup

      (INTEGER_OPTIONS + FLOAT_OPTIONS).each do |key|
        value = parameters.delete(key) || parameters.delete(key.to_sym)
        next if value.nil?
        options[key] = INTEGER_OPTIONS.include?(key) ? value.to_i : value.to_f
      end

      parameters['options'] = options unless options.empty?
      parameters
    end

    # The ollama-ai gem raises without the server's message, so a 500 arrives
    # unexplained. Leave the exchange next to the run for diagnosis.
    def dump_failure(error, parameters, messages)
      stamp = Time.now.strftime('%H%M%S')
      body  = error_body(error)

      File.write File.join(OUTDIR, "failed-#{stamp}.request.json"),
                 JSON.pretty_generate(parameters.merge('messages' => messages))
      File.write File.join(OUTDIR, "failed-#{stamp}.response.txt"), body.to_s

      Run.log "request/response dumped to #{OUTDIR}/failed-#{stamp}.*"
      Run.log "server said: #{body.to_s[0, 500]}" if body
    rescue
      nil
    end

    def error_body(error)
      response = error.respond_to?(:response) ? error.response : nil
      return response[:body] if response.is_a?(Hash)
      error.payload if error.respond_to?(:payload)
    end
  end

  OLlama.singleton_class.prepend(OllamaOptionsFix)
end
