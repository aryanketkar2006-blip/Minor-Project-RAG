"""Fixed replies for greetings and similar messages (no search, no LLM call)."""

HELP = "I can help with government schemes: benefits, eligibility, documents and how to apply."
HELP_HI = "मैं सरकारी योजनाओं के लाभ, पात्रता, दस्तावेज़ और आवेदन के बारे में मदद कर सकता हूँ।"
HELP_GU = "હું સરકારી યોજનાઓના લાભ, પાત્રતા, દસ્તાવેજો અને અરજી વિશે મદદ કરી શકું છું."
STATES = ("Chhattisgarh, Delhi, Gujarat, Haryana, Jharkhand, Madhya Pradesh, "
          "Maharashtra, Rajasthan, Uttar Pradesh and Uttarakhand")

REPLIES = [
    ({"hi", "hello", "hey", "hii", "hiii", "hi there", "hello there", "hello sir", "hello madam",
      "namaste", "namaskar", "good morning", "good afternoon", "good evening"},
     "Hello! " + HELP),
    ({"how are you", "how r u", "kaise ho", "aap kaise ho", "kem cho"},
     "I'm doing well, thank you! " + HELP),
    ({"who are you", "what are you", "what is your name", "are you a bot"},
     "I am an AI assistant for government schemes. " + HELP),
    ({"what can you do", "help", "help me", "i need help", "can you help me"},
     HELP + ' Try asking: "What documents are needed for Ladli Behna?"'),
    ({"which states do you cover", "which states", "what states do you cover"},
     f"I cover schemes from {STATES}."),
    ({"how to use this", "how do i use this", "how does this work"},
     "Type a question with the scheme name or your need, and choose your state if you can."),
    ({"ok", "okay", "great", "nice", "good", "cool", "awesome"},
     "Glad to help! Ask me about any scheme."),
    ({"thanks", "thank you", "thankyou", "thanks a lot", "thank you so much", "ok thanks",
      "okay thanks", "dhanyavad", "shukriya"},
     "You're welcome! Ask me about any other scheme."),
    ({"bye", "goodbye", "see you", "good night"}, "Goodbye! Have a nice day."),
    ({"नमस्ते", "नमस्कार", "हेलो", "हैलो", "कैसे हो", "आप कैसे हो"}, "नमस्ते! " + HELP_HI),
    ({"धन्यवाद", "शुक्रिया"}, "आपका स्वागत है! किसी और योजना के बारे में पूछ सकते हैं।"),
    ({"નમસ્તે", "કેમ છો"}, "નમસ્તે! " + HELP_GU),
    ({"આભાર"}, "તમારું સ્વાગત છે! બીજી કોઈ યોજના વિશે પૂછી શકો છો."),
]


def reply(message: str) -> str | None:
    """Answer only when the whole message is small talk, so real questions still go to search."""
    text = " ".join(message.lower().replace(",", " ").split()).strip(" .!?।")
    return next((answer for phrases, answer in REPLIES if text in phrases), None)
