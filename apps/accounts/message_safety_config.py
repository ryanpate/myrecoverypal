"""Tuning for direct-message scam protection. Every phrase, weight and limit lives here.

How a message is scored (apps/accounts/message_safety.py):
  1. Each signal below whose patterns match the subject or body adds its weight once,
     however many of its patterns match.
  2. If the sender's account is younger than NEW_ACCOUNT_DAYS, the total is multiplied
     by NEW_ACCOUNT_MULTIPLIER, and NO_ACTIVITY_BONUS is added when they have done
     nothing else on the site (no post, comment, check-in or pledge). Both only apply
     when at least one signal matched, so an ordinary first message still scores 0.
  3. Score >= HOLD_SCORE: the message is held for review.
     Score >= SUSPEND_SCORE from a new account: held, and the account can't send
     until a staff member reviews it.

Patterns are Python regular expressions, matched case-insensitively.

Deliberately NOT signals, because members use them honestly every day: religious or
spiritual words (God, higher power, pray, blessed), illness on its own, money
struggles ("money is tight"), relapse. Illness only counts in ILLNESS_PATTERNS when
the same message also matches a money or inheritance signal.
"""

# --- Who counts as new -------------------------------------------------------------
NEW_ACCOUNT_DAYS = 7
NEW_ACCOUNT_MULTIPLIER = 1.5
NO_ACTIVITY_BONUS = 2

# --- What happens --------------------------------------------------------------------
HOLD_SCORE = 5
SUSPEND_SCORE = 10  # only for new accounts

# --- Rate limits -----------------------------------------------------------------------
# A new account may start conversations with this many different members in any
# rolling 24 hours. Members they have already exchanged messages with don't count.
NEW_CONVERSATIONS_PER_DAY = 5

# The same (or nearly the same) message sent to this many OTHER members in the window
# below is held when it goes to one more.
DUPLICATE_RECIPIENT_LIMIT = 2
DUPLICATE_WINDOW_HOURS = 24
DUPLICATE_SIMILARITY = 0.9       # 0-1; 1.0 means identical after normalising
DUPLICATE_MIN_LENGTH = 40        # shorter messages ("Welcome!") are never duplicates

# The send form refuses longer messages, so every delivered message is scored in
# full. The patterns above have bounded repeats, so this stays fast.
MAX_MESSAGE_CHARS = 10000
# Duplicate detection compares only the start of each message (comparison is
# quadratic in length). A broadcast with a padded, identical start still matches.
MAX_COMPARED_CHARS = 2000

# --- Signals: name -> (weight, patterns) ---------------------------------------------
SIGNALS = {
    # "$5.2 million", "5 million dollars", "USD", "$1,500,000"
    'large_money': (4, [
        r'\$\s?\d[\d,.]{0,20}\s{0,3}(million|billion|mil|m)\b',
        r'\b\d[\d,.]{0,20}\s{0,3}(million|billion)\b',
        r'\b(million|billion)\s+(dollars|usd|euros?|pounds)\b',
        r'\busd\b',
        r'\bus\$',
        r'\$\s?\d{1,3}(,\d{3}){2,}',
    ]),
    'inheritance': (4, [
        r'\binheritance\b',
        r'\bnext[\s-]of[\s-]kin\b',
        r'\bbeneficiar(y|ies)\b',
        r'\bfunds?\s+transfer\b',
        r'\btransfer\s+(of\s+)?(the\s+|this\s+|my\s+)?funds?\b',
        r'\bworthy\s+cause\b',
        r'\bcharit(y|able)\s+(donation|organi[sz]ation|home|work|project)s?\b',
        r'\bdonate\s+(the|this|my)\s+(money|funds?|sum|fortune)\b',
        r'\bwidow\s+of\b',
        r'\bthe\s+late\s+(mr|mrs|husband|wife)\b',
        r'\bleft\s+to\s+me\s+by\s+my\s+(late\s+)?(husband|wife|father)\b',
    ]),
    'off_site_contact': (3, [
        r'[\w.+-]{1,64}@[\w-]{1,63}\.[\w.]{2,63}',            # email address
        r'(\+?\d[\s().-]?){9,15}\d',                        # phone number (10-16 digits)
        r'\bwhats\s?app\b',
        r'\btelegram\b',
        r'\bsignal\s+app\b',
        r'\b(kik|wechat|viber|google\s+chat|hangouts)\b',
        r'\b(email|text|contact|reach)\s+me\s+(at|on|via)\b',
    ]),
    'financial_scheme': (4, [
        r'\b(won|win|winner\s+of)\s+(a|the)\s+(lottery|jackpot|prize|draw)\b',
        r'\blottery\s+(winner|prize|win|claim)\b',
        r'\byou\s+(have\s+)?(won|been\s+selected)\s+(a|the|\$)',
        r'\binvestment\s+(opportunity|plan|platform|scheme)\b',
        r'\bguaranteed\s+(profit|returns?)\b',
        r'\bwire\s+transfer\b',
        r'\b(western\s+union|moneygram)\b',
        r'\b(buy|send|purchase)\s+(me\s+)?(an?\s+|some\s+)?(\w+\s+)?gift\s+cards?\b',
        r'\bbank\s+(details|account\s+(details|number))\b',
        r'\b(routing|account)\s+number\b',
        r'\b(pay|send)\s+(a|the|your)\s+(small\s+)?(processing|transfer|release|clearance)\s+fee\b',
    ]),
    # Weak on its own: members in gambling recovery talk about crypto and trading.
    # It adds up only alongside other signals.
    'crypto': (1.5, [
        r'\b(crypto|cryptocurrency|bitcoin|btc|usdt|ethereum|forex)\b',
    ]),
}

# Counted (as 'illness_with_money') only when the message also matches
# 'large_money', 'inheritance' or 'financial_scheme'.
ILLNESS_WITH_MONEY_WEIGHT = 3
ILLNESS_PATTERNS = [
    r'\bcancer\b',
    r'\bterminal(ly)?\s+ill\b',
    r'\bstage\s+(4|iv|four)\b',
    r'\b(months|weeks)\s+to\s+live\b',
    r'\bdying\b',
]
ILLNESS_NEEDS_ONE_OF = ('large_money', 'inheritance', 'financial_scheme')

# Shown to admins next to a held message.
DUPLICATE_SIGNAL = 'duplicate_broadcast'
SUSPENDED_SIGNAL = 'sender_suspended'
