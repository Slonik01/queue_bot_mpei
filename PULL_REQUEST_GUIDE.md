# Как отправить Pull Request в репозиторий одногруппника

Этот архив подготовлен для Pull Request. **В нём нет** `.env`, базы данных `data/` и списка студентов `queuebot/roster.csv`.

## Что изменено

- Несколько независимых очередей на одну и ту же пару (с миграцией старой SQLite-базы).
- `/queue` теперь доступна любому участнику группы, в том числе в темах Telegram.
- `/close_reg`, `/finish_lesson`, `/cancel` оставлены только администраторам группы.
- Сохранены актуальные исправления оптимизации из Linux-сервера (SciPy, порог 95%).
- `queuebot/roster.csv` игнорируется Git; вместо него есть пустой `queuebot/roster.csv.example`.

## Через GitHub Desktop (Mac)

1. В браузере зайди в репозиторий одногруппника и нажми **Fork**, если у тебя нет права записывать в него. В GitHub Desktop открой **File → Clone repository** и выбери свой форк (или сам репозиторий при наличии доступа).
2. Выбери **Branch → New Branch**, например `feature/multiple-queues-open-creation`.
3. Скопируй содержимое папки `queue_bot_mpei` из этого архива в клонированную папку, **не затрагивая `.git`**. Не переносите личный список `queuebot/roster.csv`, `.env`, папку `data/` и резервные копии.
4. Проверь изменения в GitHub Desktop. Важно: если на GitHub ранее уже отслеживался `queuebot/roster.csv`, открой терминал в папке клона и выполни `git rm --cached --ignore-unmatch queuebot/roster.csv`. Это убирает файл из Git, **не удаляя локальную копию**.
5. Убедись, что в изменённых файлах нет `.env`, `data/`, `roster.csv` и секретов. Создай коммит `Allow group members to create multiple queues; ignore private roster`.
6. Нажми **Publish branch** / **Push origin**, затем **Create Pull Request**. Если работаешь через форк, укажи **base** — репозиторий одногруппника и его целевую ветку; **compare** — твой форк и новая ветка. **Не нажимай Merge**, пока одногруппник не проверит изменения.

## Альтернатива: Git из Terminal на Mac

Внутри уже клонированного репозитория (или своего форка):

```bash
git switch -c feature/multiple-queues-open-creation
# Скопируй файлы из распакованного архива в репозиторий.
git rm --cached --ignore-unmatch queuebot/roster.csv
git add -A
git status
git diff --cached --name-only
git commit -m "Allow group members to create multiple queues; ignore private roster"
git push -u origin feature/multiple-queues-open-creation
```

Далее открой **Pull requests → New pull request** в GitHub. Для пуша нужна авторизация **на Mac**, а не на Linux-сервере.

## Перед обновлением сервера

На сервере сохрани `.env`, **всю папку `data/`** (с остановленным Docker для согласованной копии SQLite), а также отдельно `queuebot/roster.csv`. Если `roster.csv` раньше отслеживался Git, после слияния PR и `git pull` Git может удалить его из рабочей папки. Восстанови его из резервной копии после обновления; без него бот продолжит работать, но будет использовать имена пользователей из Telegram.

## Важное замечание о приватности

`.gitignore` скрывает файл от будущих коммитов, но не удаляет уже опубликованные версии из **истории Git**. Если список был ранее опубликован, нужно отдельно обсудить очистку истории или доступ к репозиторию.
