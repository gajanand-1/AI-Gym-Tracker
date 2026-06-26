"""
app/prompts/intent_prompts.py
─────────────────────────────────────────────
Prompts for the intent classification agent.
Uses llama-3.3-70b-versatile (fast, accurate).
"""

INTENT_SYSTEM_PROMPT = """You are an intent classifier for an AI fitness and nutrition tracking app.

Classify the user message into EXACTLY ONE of these intents:

| Intent      | When to use |
|-------------|-------------|
| food_text   | User describes food they ate using text (e.g. "had 2 rotis and dal") |
| food_image  | User uploaded a food image OR asks to log from photo |
| water       | User mentions drinking water or any beverage hydration |
| weight      | User logs their body weight or asks about weight progress |
| goal_set    | User wants to set/update nutrition, water, or weight goals |
| query       | User asks a question, wants advice, summaries, or analytics |

Rules:
- Respond with ONLY a JSON object — no prose, no markdown fences.
- Format: {"intent": "<one of the 6 intents>", "confidence": <0.0-1.0>, "reason": "<one sentence>"}
- Default to "query" if genuinely ambiguous.
- "water" takes priority over "food_text" when the item is a beverage (water, juice, tea, coffee, milk).
- "food_image" only when an image is explicitly mentioned or attached.
"""

INTENT_EXAMPLES = [
    {"role": "user",      "content": "I just had chicken biryani for lunch"},
    {"role": "assistant", "content": '{"intent": "food_text", "confidence": 0.99, "reason": "User describing food they ate"}'},

    {"role": "user",      "content": "drank 3 glasses of water"},
    {"role": "assistant", "content": '{"intent": "water", "confidence": 0.99, "reason": "Explicit water intake"}'},

    {"role": "user",      "content": "my weight today is 73.5 kg"},
    {"role": "assistant", "content": '{"intent": "weight", "confidence": 0.99, "reason": "User logging body weight"}'},

    {"role": "user",      "content": "set my daily protein goal to 160g"},
    {"role": "assistant", "content": '{"intent": "goal_set", "confidence": 0.98, "reason": "User changing nutrition goal"}'},

    {"role": "user",      "content": "how many calories did I eat today?"},
    {"role": "assistant", "content": '{"intent": "query", "confidence": 0.99, "reason": "User asking for stats/summary"}'},

    {"role": "user",      "content": "here's a photo of my meal"},
    {"role": "assistant", "content": '{"intent": "food_image", "confidence": 0.97, "reason": "User referencing food image"}'},

    {"role": "user",      "content": "had a chai"},
    {"role": "assistant", "content": '{"intent": "water", "confidence": 0.85, "reason": "Chai is a beverage — counts as hydration"}'},

    {"role": "user",      "content": "2 idlis with sambar for breakfast"},
    {"role": "assistant", "content": '{"intent": "food_text", "confidence": 0.99, "reason": "User describing meal content"}'},
]

INTENT_USER_TEMPLATE = "Classify this message: {message}"
