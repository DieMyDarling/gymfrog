"""Telegram's command menu uses the client's language. Screens use the profile."""
def commands(language):
    labels=(['Workouts in chat','Open mini app','My statistics','Choose language','Help']
            if language=='en' else ['Тренировки в чате','Открыть миниаппку','Моя статистика','Выбрать язык','Справка'])
    return [{'command':name,'description':label} for name,label in zip(('start','app','stats','language','help'),labels)]
