#!/bin/bash
# Quick start script for OmniGuide

set -e

echo "🚀 OmniGuide Quick Start Setup"
echo "=============================="

# Check Python version
PYTHON_VERSION=$(/opt/homebrew/bin/python3.13 --version 2>&1 | awk '{print $2}' | cut -d. -f1,2)
echo "✓ Python $PYTHON_VERSION detected"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "📦 Creating virtual environment..."
    /opt/homebrew/bin/python3.13 -m venv .venv
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source .venv/bin/activate

# Install dependencies
echo "📚 Installing dependencies..."
pip install --upgrade pip --quiet

# Install core dependencies
pip install pydantic>=2.6.0 --quiet
pip install pydantic-settings>=2.2.0 --quiet
pip install fastapi>=0.110.0 --quiet
pip install uvicorn>=0.28.0 --quiet
pip install openai>=1.14.0 --quiet
pip install httpx>=0.27.0 --quiet
pip install structlog>=24.1.0 --quiet
pip install prometheus-client>=0.20.0 --quiet

# Install dev dependencies
pip install pytest>=8.1.0 --quiet
pip install pytest-asyncio>=0.23.0 --quiet
pip install click>=8.0.0 --quiet

echo ""
echo "✅ Setup Complete!"
echo ""
echo "Next steps:"
echo "1. Configure your API key:"
echo "   cp .env.example .env"
echo "   # Edit .env with your OPENAI_API_KEY"
echo ""
echo "2. Run the API server:"
echo "   python -m uvicorn omniguide.api:app --reload"
echo ""
echo "3. Run evaluation benchmarks:"
echo "   python -m omniguide.cli benchmark --verbose"
echo ""
echo "4. Run tests:"
echo "   pytest tests/ -v"
echo ""
echo "📚 API docs available at: http://localhost:8000/docs"
echo ""
