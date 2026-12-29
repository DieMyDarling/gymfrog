def telegram_language(code):
    if isinstance(code, str) and code.strip().lower().replace('_', '-').split('-')[0] == 'en':
        return 'en'
    return 'ru'
