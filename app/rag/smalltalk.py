"""Canned replies for greetings and "what can you do?", answered without retrieval or the LLM.

Only messages that are *entirely* small talk match, so "hi, where did he study?" still goes
through RAG. Answering these here is instant, free (no Groq quota) and always worded the same.
"""

import re

_NAME = r"(?:\s+(?:there|all|everyone|sid|siddharth|bot|ask sid))?"
_GREETING = re.compile(
    r"^(?:hi+|hello+|hey+|hiya|heya|yo|howdy|greetings|namaste|hola|sup|what'?s up"
    r"|good (?:morning|afternoon|evening|day))" + _NAME + r"$"
)
_HELP = re.compile(
    r"^(?:help|menu|start|who are you|what are you|what is this|what can you do"
    r"|what can i ask(?: you)?|what do you do|how does this work|how can you help(?: me)?)$"
)
_THANKS = re.compile(r"^(?:thanks?(?: you)?|thank u|thx|ty|cheers|great|cool|ok(?:ay)?|nice)$")

CAPABILITIES = """\
I'm Ask Sid, an assistant that answers questions about Siddharth Kumar's work, using only \
Siddharth's own public documents. You can ask me about:

- **Experience**: internships at Belvilla, Hi-Tech Digital Solutions and the Speech Research Lab
- **Publications**: the BAANI (Punjabi) and Vaachika (Marathi) neural vocoder papers
- **Projects**: NeuroNote, sentiment forecasting, the NVIDIA case study and this chatbot
- **Skills**: LLMs and RAG, speech and NLP, ML frameworks, data engineering and BI tools
- **Education**: degrees and achievements

Every answer cites the document it came from, and if the documents don't cover something, \
I'll say so. Try "What papers has Siddharth published?\""""

GREETING = "Hi! " + CAPABILITIES
THANKS = "You're welcome! Ask me anything else about Siddharth's work, projects or publications."


def _clean(message: str) -> str:
    text = message.strip().lower().replace("’", "'")
    text = re.sub(r"[!?.,:;~\s]+$", "", text)  # trailing punctuation: "hi!!", "help?"
    text = re.sub(r"^[!?.,:;~\s]+", "", text)
    return re.sub(r"\s+", " ", text)


def reply_for(message: str) -> str | None:
    """Return a canned reply if the whole message is small talk, else None (use RAG)."""
    text = _clean(message)
    if _GREETING.match(text):
        return GREETING
    if _HELP.match(text):
        return CAPABILITIES
    if _THANKS.match(text):
        return THANKS
    return None
