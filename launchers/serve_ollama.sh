# serve_ollama.sh — source it from the project root:  . launchers/serve_ollama.sh
# As the previous version's: an Ollama for this project on its own port, reading
# the shared model store; one already answering on this node is reused. Every
# line of a GREASY task file starts by sourcing it, and so does every launcher
# of launchers/one_consultation/.

PORT=${PORT:-11500}
export OLLAMA_MODELS=/gpfs/projects/bsc02/llm_models/ollama
export OLLAMA_HOST=127.0.0.1:$PORT
export PATH=/gpfs/projects/bsc02/llm_models/ollama-bin/bin:$PATH
export OLLAMA_NUM_PARALLEL=${OLLAMA_NUM_PARALLEL:-1}   # otherwise num_ctx is split between slots, in silence
export PYTHONUNBUFFERED=1

if curl -s --max-time 2 "http://$OLLAMA_HOST/api/tags" > /dev/null; then
    echo "[ollama] already answering on $OLLAMA_HOST ($(hostname))"
else
    mkdir -p logs
    nohup ollama serve > "logs/ollama-$(hostname).log" 2>&1 &
    for _ in $(seq 1 60); do
        curl -s --max-time 2 "http://$OLLAMA_HOST/api/tags" > /dev/null && break
        sleep 1
    done
    echo "[ollama] started on $OLLAMA_HOST ($(hostname), log: logs/ollama-$(hostname).log)"
fi
