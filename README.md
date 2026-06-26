# 💪 AI Gym Tracker

> **AI-powered fitness & nutrition tracking** — log meals via text or photo, track water and weight, get personalised coaching insights. Powered by [Groq LPU](https://groq.com) free tier.

[![Streamlit](https://img.shields.io/badge/Streamlit-1.40+-red)](https://streamlit.io)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-blue)](https://langchain-ai.github.io/langgraph/)
[![Groq](https://img.shields.io/badge/Groq-Free_Tier-orange)](https://console.groq.com)
[![Python](https://img.shields.io/badge/Python-3.11+-green)](https://python.org)

---

## ✨ Features

| Feature | Description |
|---|---|
| **📝 Text Food Logging** | "Had 2 rotis with dal makhani and lassi for dinner" |
| **📷 Image Food Logging** | Upload a meal photo → AI detects items → edit → confirm |
| **💧 Water Tracking** | Quick-add buttons + custom amount + daily progress |
| **⚖️ Weight Tracking** | Log weight, BMI, trend analysis, ETA to goal |
| **🤖 AI Coach** | Ask anything about your nutrition, get personalised insights |
| **🎯 Goal Setting** | Daily calories, protein, water goals; weight goal with timeline |
| **📊 Analytics** | Macro charts, weight history, weekly summaries, logging streak |
| **🇮🇳 Indian Food DB** | 200+ Indian dishes always available (no API needed) |
| **4-Layer Cascade** | USDA → OpenFoodFacts → Indian DB → LLM estimation (never fails) |

---

## 🏗️ Architecture

```
Streamlit UI (7 pages)
        │
        ▼
LangGraph Workflow
  Intent Agent → [Food Text | Vision | Water | Weight | Coach] Agent
                        → Nutrition Agent (4-layer cascade)
                        → DB Agent → Response Agent
        │
        ▼
SQLite Database (9 tables)

External APIs: Groq (vision + text LLM) · USDA · OpenFoodFacts
```

### LLM Models (all free via Groq)

| Task | Model |
|---|---|
| Vision / Image Analysis | `meta-llama/llama-4-scout-17b-16e-instruct` |
| Intent + Food Extraction | `llama-3.3-70b-versatile` |
| AI Coaching | `llama-3.3-70b-versatile` |
| Water / Weight Parsing | `llama3-8b-8192` |

---

## 🚀 Quick Start

### 1. Get API Keys (free)

| Key | Where to get | Required? |
|---|---|---|
| **GROQ_API_KEY** | [console.groq.com](https://console.groq.com) | ✅ Required |
| **USDA_API_KEY** | [fdc.nal.usda.gov/api-key-signup](https://fdc.nal.usda.gov/api-key-signup.html) | Optional (fallbacks active) |

### 2. Local Setup

```bash
# Clone / navigate to project
cd ai_gym_tracker

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your GROQ_API_KEY

# Run the app
streamlit run app/main.py
```

### 3. Streamlit Cloud Deployment

1. Push this repository to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io) → New app
3. Set **Main file path** to `app/main.py`
4. Add secrets in the Streamlit Cloud dashboard:

```toml
[api_keys]
GROQ_API_KEY = "gsk_..."
USDA_API_KEY = "your_key_here"

[app]
DB_PATH = "/mount/src/ai_gym_tracker/data/gym_tracker.db"
UPLOAD_DIR = "/mount/src/ai_gym_tracker/data/uploads"
```

---

## 📁 Project Structure

```
ai_gym_tracker/
├── app/
│   ├── agents/          # 10 LangGraph agent nodes
│   ├── graph/           # StateGraph builder + runner
│   ├── tools/           # USDA, OpenFoodFacts, Indian DB, CRUD helpers
│   ├── services/        # Business logic layer
│   ├── models/          # Pydantic v2 schemas + LangGraph state
│   ├── database/        # SQLite schema, connection, migrations
│   ├── prompts/         # LLM system prompts + templates
│   ├── vision/          # Image processor + Groq vision wrapper
│   ├── ui/              # Streamlit pages (7 pages + charts)
│   ├── utils/           # Helpers, unit converter, date utils
│   ├── data/            # indian_foods.json (202 items)
│   ├── config.py        # Central config (env + Streamlit secrets)
│   └── main.py          # Streamlit entry point
├── data/
│   ├── gym_tracker.db   # SQLite database (auto-created)
│   └── uploads/         # Uploaded food images (temp)
├── tests/               # pytest test suite
├── requirements.txt
├── .env.example
└── .streamlit/
    └── secrets.toml.example
```

---

## 💬 Usage Examples

### Text Food Logging (Chat page)
```
"Had 2 rotis with dal makhani and a glass of lassi for dinner"
"200g grilled chicken breast with salad for lunch"
"Breakfast: oats with banana and a cup of chai"
"Ate a medium bowl of chicken biryani"
```

### Water Logging
```
"Drank 3 glasses of water"
"Had 500ml water"
"Drank 2 liters today"
```

### Weight Logging
```
"Weighed 73.5 kg this morning"
"162 lbs today"
"My weight is 68 kg"
```

### Goal Setting
```
"Set my daily calorie goal to 1800"
"My target weight is 65 kg"
"I am 175cm tall, 28 years old, moderately active"
"Set my protein goal to 160g"
```

### AI Coach Queries
```
"How many calories did I eat today?"
"Am I hitting my protein goal this week?"
"What should I eat for dinner to hit my macros?"
"Show me my weight loss progress"
"Give me a summary of this week"
```

---

## 🧪 Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_db.py -v
pytest tests/test_nutrition.py -v

# With coverage
pytest tests/ --cov=app --cov-report=term-missing
```

---

## 🗄️ Database Schema

9 SQLite tables:
- `users` — user profile (multi-user ready)
- `daily_goals` — nutrition + water targets
- `meals` — meal sessions
- `meal_items` — individual food items per meal
- `water_logs` — water intake entries
- `weight_logs` — daily weight measurements
- `weight_goals` — weight target + timeline
- `daily_summary` — pre-computed daily cache
- `conversations` — AI chat history

---

## 🔧 Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | — | Required for all LLM features |
| `USDA_API_KEY` | — | Optional; enables Layer 1 of nutrition cascade |
| `DB_PATH` | `./data/gym_tracker.db` | SQLite database location |
| `UPLOAD_DIR` | `./data/uploads` | Uploaded image storage |
| `LOG_LEVEL` | `INFO` | Logging level |
| `DEFAULT_USER_ID` | `1` | Single-user mode default |

---

## 📜 License

MIT — free for personal and commercial use.

---

> **Built with**: LangGraph · LangChain · Groq · Streamlit · Plotly · SQLite · Pydantic v2
