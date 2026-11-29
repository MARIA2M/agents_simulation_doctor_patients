require 'json'
require 'time'
require 'fileutils'

# Per-run configuration, taken from the environment:
#
#   RUN_ID       name of this run                     (default: timestamp)
#   RUNS_DIR     where runs are written               (default: ./runs)
#   ENDPOINT     file under ~/.scout/etc/AI to use    (default: gepeto)
#   TEMPERATURE  sampling temperature                 (default: 0.7)
#
# Every run writes to its own directory, next to a manifest.json holding what is
# needed to interpret its outputs later.

BASE            = __dir__
RUN_ID          = ENV['RUN_ID'] || Time.now.strftime('%Y%m%d-%H%M%S')
OUTDIR          = File.join(ENV['RUNS_DIR'] || File.join(BASE, 'runs'), RUN_ID)
ENDPOINT        = (ENV['ENDPOINT'] || 'gepeto').to_sym
ENDPOINT_CONFIG = File.expand_path("~/.scout/etc/AI/#{ENDPOINT}")

module Run
  def self.log(message)
    warn "[#{RUN_ID}] #{message}"
  end

  def self.abort!(message)
    abort "[#{RUN_ID}] #{message}"
  end

  def self.temperature
    value = ENV['TEMPERATURE'].to_s.strip
    return 0.7 if value.empty?
    abort! "TEMPERATURE is not a number: #{value.inspect}" unless value =~ /\A[0-9]+(\.[0-9]+)?\z/
    value.to_f
  end

  # An agent held at TEMPERATURE for the whole interview: a plain `option` is
  # cleared after every assistant reply, `sticky_option` is not.
  def self.agent
    agent = LLM.agent endpoint: ENDPOINT
    agent.start_chat.message 'sticky_option', "temperature #{TEMPERATURE}"
    abort! 'temperature option missing from start_chat' unless sticky?(agent)
    agent
  end

  def self.sticky?(agent)
    agent.start_chat.any? { |message| Hash === message && message[:role].to_s == 'sticky_option' }
  end

  def self.manifest
    {
      run_id:          RUN_ID,
      endpoint:        ENDPOINT.to_s,
      temperature:     TEMPERATURE,
      endpoint_config: endpoint_config,
      scout_commits:   scout_commits,
      ruby:            RUBY_VERSION,
      hostname:        (`hostname`.strip rescue nil),
      server_side:     SERVER_SIDE,
      started_at:      Time.now.iso8601
    }
  end

  def self.endpoint_config
    File.readlines(ENDPOINT_CONFIG).reject { |line| line =~ /^\s*key:/ }.map(&:strip).reject(&:empty?)
  end

  # Commit SHAs rather than gem versions: both published scout-ai gems are
  # broken, so the Gemfile pulls everything from git.
  def self.scout_commits
    File.readlines(File.join(BASE, 'Gemfile.lock')).each_cons(2).map { |line, following|
      [line[%r{mikisvaz/(\S+)}, 1], following[/revision:\s*(\S+)/, 1]] if following =~ /revision:/
    }.compact.to_h
  rescue
    {}
  end

  # Measurements of gepeto, not settings: they shape the outputs, are invisible
  # from the client, and may change without notice. Taken on 2026-08-12.
  SERVER_SIDE = {
    reasoning_enabled: true,      # a one-sentence request returned 1001 output tokens
    output_token_cap:  '~1000',   # the 1001 looks like a cap, not a natural stop
    seed:              'not exposed',
    batching:          'concurrent users - suspected source of non-determinism',
    note: 'gepeto is stochastic even at temperature 0; the same weights ' \
          '(glm-4.7-flash:q8_0, sha256 f588f32561a4) are deterministic served ' \
          'locally, so the randomness is infrastructural.'
  }
end

TEMPERATURE = Run.temperature

Run.abort! "no endpoint config: #{ENDPOINT_CONFIG}" unless File.exist?(ENDPOINT_CONFIG)
Run.log "endpoint #{ENDPOINT}, temperature #{TEMPERATURE} -> #{OUTDIR}"

FileUtils.mkdir_p OUTDIR
File.write File.join(OUTDIR, 'manifest.json'), JSON.pretty_generate(Run.manifest)
