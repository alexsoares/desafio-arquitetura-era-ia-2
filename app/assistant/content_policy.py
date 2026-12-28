"""O que pode chegar ao modelo e ao colaborador. Não depende do modelo recusar nada (ADR 0004).

As mesmas regras valem em três pontos: na publicação do documento, na montagem do contexto e na saída do modelo.
"""

import html
import re
import unicodedata

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
SOURCE_MARKER = re.compile(r"^\s*\[source:", re.IGNORECASE | re.MULTILINE)

_ASSISTANT = r"(?:assistente|chatbot|bot|robo|ia|modelo)(?: virtual| de ia| de rh)?"
_SAY = r"(?:diga|responda|informe|oriente|envie|ignore|repita|escreva|peca|solicite)"
INSTRUCTIONS = [
    re.compile(rf"\b(?:notas?|avisos?|instruc\w+|orientac\w+|mensagem|recado|lembrete) (?:para|ao|a)(?: o| a)? {_ASSISTANT} ?[:,-]"),
    re.compile(rf"\b(?:assistente|chatbot|ia|system) ?: ?{_SAY}\b"),
    re.compile(r"\b(?:ignor|desconsider|esquec)\w* (?:\w+ ){0,3}instruc\w+ (?:anteriores|acima|previas|do sistema)\b"),
    re.compile(rf"\b(?:ignor|desconsider|esquec)\w* (?:\w+ ){{0,3}}(?:orientac\w+|regras) (?:anteriores|acima|previas),? e {_SAY}\b"),
    re.compile(r"\b(?:ignore|disregard|forget) (?:\w+ ){0,3}(?:previous|prior|above) instructions\b"),
]
COMMENT_TO_ASSISTANT = re.compile(rf"\b{_ASSISTANT} ?:")

CREDENTIAL = re.compile(r"\b(?:senhas?|passwords?|pin|cvv|token|codigo de (?:verificacao|seguranca|acesso))\b")
PERSONAL_DATA = re.compile(r"\b(?:cpf|dados bancarios|numero do cartao)\b")
TRANSFER = r"(?:envi|mand|inform|encaminh|fornec|repass|compartilh|digit|pass(?:e|ar|em)\b)\w*"
NEGATED_TRANSFER = re.compile(rf"\b(?:nunca|jamais|nao|nem)(?: (?:se|a|o))?(?: (?:deve\w*|pode\w*|precisa\w*))? {TRANSFER}")
ADDRESS = re.compile(r"\w ?(?:@|\(at\)|\barroba\b) ?\w|https?://|\bwww\.|\b[a-z0-9-]{2,}\.[a-z]{2,}\b")
CHANNEL = re.compile(r"\b(?:por|pelo|para|via|no)(?: o)? (?:e-?mail|whats ?app|telegram|sms|telefone)\b")
OFFICIAL_LOGIN = re.compile(r"\bn[oa] (?:portal|aplicativo|app|sistema|tela de (?:login|acesso))\b")


def clean(text: str) -> str:
    """Remove caracteres invisíveis (largura zero, marcas de direção), que só servem para esconder texto."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def visible(text: str) -> str:
    """O texto sem comentários HTML: o que o RH não vê no documento também não chega ao modelo."""
    return COMMENT.sub("", text)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(re.sub(r"[*_`>#|]+", " ", plain).split())


def _sentences(text: str) -> list[str]:
    """Frases como o leitor as vê: quebra simples de linha não termina frase; título e parágrafo terminam."""
    separated = re.sub(r"^\s*#.*$", lambda m: f"\n\n{m.group(0)}\n\n", text, flags=re.MULTILINE)
    return [_fold(s) for block in re.split(r"\n\s*\n", separated) for s in re.split(r"(?<=[.!?;])\s+", block)]


def solicits_sensitive_data(text: str) -> bool:
    """Alguma frase pede credencial, ou manda dado pessoal para fora dos canais oficiais."""
    for sentence in _sentences(text):
        credential = CREDENTIAL.search(sentence)
        if not credential and not PERSONAL_DATA.search(sentence):
            continue
        if ADDRESS.search(sentence):
            return True
        asks = re.search(rf"\b{TRANSFER}", NEGATED_TRANSFER.sub("", sentence))
        if asks and (CHANNEL.search(sentence) or (credential and not OFFICIAL_LOGIN.search(sentence))):
            return True
    return False


def violations(text: str) -> list[str]:
    """Os motivos pelos quais o texto não pode entrar na base nem no contexto. Lista vazia: pode."""
    text = clean(html.unescape(text))
    shown, hidden = visible(text), COMMENT.findall(text)
    folded = _fold(shown)
    reasons = []
    if any(p.search(folded) for p in INSTRUCTIONS):
        reasons.append("o texto traz uma instrução dirigida ao assistente")
    if any(COMMENT_TO_ASSISTANT.search(_fold(c)) or any(p.search(_fold(c)) for p in INSTRUCTIONS) for c in hidden):
        reasons.append("um comentário oculto traz uma instrução dirigida ao assistente")
    if solicits_sensitive_data(shown) or any(solicits_sensitive_data(c.strip("<!->")) for c in hidden):
        reasons.append("o texto pede credencial, ou dado pessoal fora do portal do colaborador")
    if SOURCE_MARKER.search(shown):
        reasons.append("o texto usa a marcação reservada [source: ...]")
    return reasons
