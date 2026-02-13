from prompts.alyx_generic import PROMPT_ALYX_QUESTION, PROMPT_ALYX_LETTER_THEME
from alyx_core import generate_response_ollama
from actions.letter_theme import generate_theme_letter_ollama



def _question():
    response = generate_response_ollama(PROMPT_ALYX_QUESTION, max_tokens=500)
    return response

def letter_and_theme():
    letter = _question()
    theme_letter = generate_theme_letter_ollama(PROMPT_ALYX_LETTER_THEME + '\n\n' + letter, max_tokens=20)
    return [theme_letter, letter]