# Расписание ГГПК

Бесплатная публикация сайта через GitHub Pages и автоматические проверки через GitHub Actions.

## Публикация
1. Откройте **Settings → Pages**.
2. В разделе **Build and deployment** выберите **GitHub Actions**.
3. Запустите workflow **Publish GGPK schedule** во вкладке Actions.

## Автоматическая проверка ВК
Для обращения к VK API добавьте в **Settings → Secrets and variables → Actions** секрет `VK_ACCESS_TOKEN`.
Без секрета сайт всё равно опубликуется, но автоматическая проверка ВК будет пропущена.

Источник расписания: публичная группа ВК [ГГПК](https://vk.com/public216202806).

## Android
Исходный Android-проект и APK собираются отдельно в CodeAssist. GitHub Pages публикует только веб-сайт; он не запускает Android-приложение или сервер FastAPI.

Автоматическая проверка обновлений расписания VK запускается GitHub Actions по расписанию и при изменениях в main.
