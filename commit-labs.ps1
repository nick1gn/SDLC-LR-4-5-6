# Запускать в корне проекта ПОСЛЕ проверки, из PowerShell.
# Git запомнит автора из настроек вашего ПК. Скрипт НЕ отправляет код на GitHub.
$ErrorActionPreference = 'Stop'
if (-not (Test-Path .git)) { throw 'Запустите из корня проекта с исходной историей Git' }
Write-Host 'Первый коммит ЛР 3 уже находится в истории. Создаём коммиты ЛР 4, 5, 6.'

git add main.py pawn_api.py db.py security.py seed.py requirements.txt openapi.yaml sql/ README.md .gitignore commit-labs.ps1
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить файлы ЛР 4' }
git commit -m 'Lab 4: pawnshop API, PostgreSQL schema and OpenAPI'
if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать коммит ЛР 4' }

git add Dockerfile docker-compose.yml .dockerignore .env.example
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить файлы ЛР 5' }
git commit -m 'Lab 5: Docker deployment of FastAPI and PostgreSQL'
if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать коммит ЛР 5' }

git add test_api.py postman/
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить файлы ЛР 6' }
git commit -m 'Lab 6: automated API tests and Postman collection'
if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать коммит ЛР 6' }

git log --oneline -4
Write-Host 'Коммиты созданы локально. Перед git push настройте СВОЙ fork; у вас может не быть прав на исходный origin.'
