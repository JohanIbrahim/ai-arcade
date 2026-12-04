from arcade import setting

MIN_PASSWORD = 10
MAX_PASSWORD = 256
USERNAME_PATTERN = r"[A-Za-z0-9_]{3,20}"
RESERVED_NAMES = {
    "admin", "root", "moderator", "support", "system", "staff", "api", "null",
    "administrator", "owner", "gateway", "arcade", "undefined", "anonymous",
}
BLOCKED_FRAGMENTS = {"fuck", "shit", "bitch", "cunt", "nazi", "porn", "slut", "whore"}
COMMON_PASSWORDS = {
    "password123", "password1234", "password12345", "passwordpassword", "1234567890",
    "12345678910", "123456789012", "0123456789", "0987654321", "1111111111",
    "0000000000", "1234512345", "1122334455", "qwertyuiop", "qwertyuiop1",
    "qwerty123456", "qwerty12345", "1q2w3e4r5t", "1qaz2wsx3edc", "zaq12wsxcde3",
    "asdfghjkl1", "asdfghjkl;", "zxcvbnm123", "iloveyou123", "iloveyou12",
    "letmein123", "welcome123", "welcome1234", "football123", "baseball123",
    "basketball", "basketball1", "superman123", "batman12345", "princess123",
    "sunshine123", "starwars123", "trustno1234", "monkey12345", "dragon12345",
    "michael1234", "charlie1234", "jordan23jordan", "liverpool1", "chelsea1234",
    "computer123", "internet123", "changeme123", "administrator", "admin12345",
    "adminadmin", "passw0rd123", "p@ssword123", "p@ssw0rd123", "abcdefghij",
    "abcd123456", "abc1234567", "aaaaaaaaaa", "secret1234", "mypassword",
    "mypassword1", "default1234", "letmeinplease", "whatever123",
    "qazwsxedcrfv", "1234qwerty", "q1w2e3r4t5", "q1w2e3r4t5y6", "1029384756",
}
RESET_MINUTES = 30
SITE_URL = setting("SITE_URL", "http://localhost:3100")
GAME_ID_PREFIX = "TQ-"
GAME_ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
GAME_ID_LENGTH = 8

ACCESS_MINUTES = 15
REFRESH_DAYS = 7
JWT_ALGORITHM = "HS256"
MIN_JWT_SECRET_BYTES = 32
LIMITS = {
    "login": (5, 900),
    "register": (10, 3600),
    "forgot": (3, 3600),
    "action": (30, 60),
    "new_game": (10, 3600),
    "leaderboard": (30, 60),
    "read": (120, 60),
}
DAILY_MODEL_ACTIONS = 300
DAILY_MODEL_TOKENS = 200000
ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
COOKIE_REFRESH_PATH = setting("COOKIE_REFRESH_PATH", "/api/auth/refresh")
