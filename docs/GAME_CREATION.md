# Добавление игры в Fun 0.5

Установите только проверенный модуль. Python получает права процесса сервера,
JavaScript выполняется в браузере на том же сайте, что и лобби. Shadow DOM
разделяет стили. Он не ограничивает доступ к данным браузера.

## Минимальный пример

Ниже — учебный вариант кликера для проверки подключения. Он не входит в каталог поставки.
Каждый блок сохраните в UTF-8 по указанному пути внутри games/demo/.
Идентификаторы в манифесте и имена каталогов должны совпадать.

### manifest.json

```json
{
  "id": "demo",
  "name": "Проверка модуля",
  "description": "Два нажатия до завершения партии",
  "version": "1.0.0",
  "api_version": 1,
  "frontend_api_version": 1,
  "min_players": 1,
  "max_players": 8
}
```

### game.py

```python
class Game:
    def start(self, context):
        self.clicks = {pid: 0 for pid in context.players}

    async def handle_action(self, player_id, payload, context):
        if payload.get("action") != "click":
            raise ValueError("Invalid action")
        self.clicks[player_id] += 1
        await context.broadcast({"type": "game.demo.hit", "payload": {}})

    def public_state(self, context):
        return {"total": sum(self.clicks[p] for p in context.players)}

    def private_state(self, player_id, context):
        return {"count": self.clicks[player_id]}

    def get_results(self, context):
        winners = [p for p in context.players if self.clicks[p] >= 2]
        if not winners:
            return None
        return {"points": {p: int(p in winners) for p in context.players},
                "winners": winners}

    def stop(self, context):
        pass
```

### frontend/index.js

```js
export function mount(root, {ui, send, on}) {
  const count = ui.element("p")
  const notice = ui.element("span")
  const button = ui.button("Нажать", () => send({action: "click"}))
  root.append(ui.card("Проверка", count, button, notice))
  on("game.demo.hit", () => { notice.textContent = "Нажатие принято" })
  return {
    update({state, personal, online}) {
      count.textContent = "Мои нажатия: " + (personal?.count ?? "—") + " / Всего: " + state.total
      button.disabled = !online || !personal
    }
  }
}
```

### frontend/style.css

```css
.card span { display: block; margin-top: 12px; color: var(--green); }
```

### rules.md

```md
## Цель
Дважды нажмите кнопку, чтобы получить одно очко.
```

Запустите заново `python -m app` и обновите страницу. Из лобби выберите
«Проверка модуля». После двух нажатий проверьте рейтинг. Сборка React и установка
npm-пакетов при добавлении такой папки не нужны. Временный тест именно этих блоков
описан в [документации клиента](FRONTEND_COMPONENTS.md).

## Как подготовить другую игру с помощью GPT

Передайте эту инструкцию и договорённости из [Game API](GAME_API.md),
[Frontend Game API](FRONTEND_GAME_API.md) и [формата наборов](ENVIRONMENT_FORMAT.md).
Опишите действия, роли, закрытую информацию, обработку отключений, условия победы
и начисления. Попросите сгенерировать только папку games/ваш_id/ с отдельными файлами,
без изменений ядра, внешних URL и зависимости от npm в браузере.

Для сверки используйте examples/quiz/. Переменные вопросы и ответы выносите в
environments/. Для обложки положите cover.webp в assets/. Параметры перед стартом
опишите в Game.Settings. Русские подписи задаются через Field(title=...).
Не передавайте правильные ответы в манифест, ресурсы, публичные события и интерфейс.
Проверяйте полученный код перед установкой. Протестируйте две вкладки в разных
профилях браузера, восстановление после обновления, повторный запуск и остановку.

## Инструмент вместо игры

Для модуля без рейтинга возьмите за основу [пример с кубиками](../examples/dice/). Укажите kind со значением tool и api_version 1. Уберите get_results, не вызывайте add_score. См. [завершение инструмента](GAME_API.md) и [компоненты интерфейса](FRONTEND_GAME_API.md).
