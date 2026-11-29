#!/bin/bash
set -e

echo "=== TPC Cineca Hackathon - Setup ==="
echo ""

# 1. Check Ruby
echo "[1/4] Checking Ruby version..."
if ! command -v ruby &> /dev/null; then
  echo "ERROR: Ruby not found. Install rbenv first:"
  echo ""
  echo "  # macOS:"
  echo "  brew install rbenv ruby-build"
  echo "  rbenv install 3.3.0"
  echo "  rbenv global 3.3.0"
  echo "  echo 'eval \"\$(rbenv init -)\"' >> ~/.zshrc && source ~/.zshrc"
  echo ""
  echo "  # Ubuntu/Debian:"
  echo "  sudo apt install -y rbenv"
  echo "  rbenv install 3.3.0"
  echo "  rbenv global 3.3.0"
  exit 1
fi

RUBY_VERSION=$(ruby --version)
echo "  Found: $RUBY_VERSION"

# 2. Check Bundler
echo ""
echo "[2/4] Checking Bundler..."
if ! command -v bundle &> /dev/null; then
  echo "  Installing bundler..."
  gem install bundler
else
  echo "  Found: $(bundle --version)"
fi

# 3. Install gems locally
echo ""
echo "[3/4] Installing gems into vendor/bundle..."
bundle install

# 4. Create endpoint config
echo ""
echo "[4/4] Setting up endpoint directory..."
mkdir -p ~/.scout/etc/AI
if [ ! -f ~/.scout/etc/AI/gepeto ]; then
  cat > ~/.scout/etc/AI/gepeto << 'ENDPOINT'
backend: openwebui
url: https://gepeto.bsc.es/api
model: glm-4.7-flash:q8_0
key: 
ENDPOINT
  echo "  Created ~/.scout/etc/AI/gepeto"
  echo "  --> Edit it and replace YOUR_API_KEY_HERE with your real key"
else
  echo "  ~/.scout/etc/AI/gepeto already exists, skipping."
fi

echo ""
echo "=== Setup complete! ==="
echo ""
echo "Test it with:"
echo "  bundle exec scout-ai llm ask -e gepeto 'Say hi'"
