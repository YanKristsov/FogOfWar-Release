# Сборка «Тумана войны» для Windows x64

Скрипт `windows/build.py` собирает графический загрузчик `FogOfWar.exe` и упаковывает его вместе с исходниками приложения, готовыми библиотеками и лицензиями. Для запуска готовой сборки установка Python не требуется.

## 1. Подготовьте инструменты

Понадобятся [Python 3.12 x64](https://www.python.org/downloads/release/python-31210/) с командой `py` и [Zig 0.13.0](https://ziglang.org/download/#release-0.13.0) в `PATH`. Откройте PowerShell в корне репозитория, где находятся `main.py` и `requirements.txt`.

~~~powershell
zig version
py -3.12 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r windows\requirements-build.txt
& $python -B -m unittest discover -v
~~~

Для проверки интерфейса из исходников выполните `& $python main.py`. Файл `windows/requirements-build.txt` включает зависимости приложения и `resvg-py` для сборки печати. В ZIP для игроков и ведущего этот инструмент не входит.

Для автотестов с двумя виртуальными экранами можно задать переменную `QT_QPA_PLATFORM` только на время тестового процесса.

~~~powershell
$previousPlatform = $env:QT_QPA_PLATFORM
try {
    $env:QT_QPA_PLATFORM = 'offscreen:configfile=tests/monitors.json'
    & $python -B -m unittest discover -v
} finally {
    $env:QT_QPA_PLATFORM = $previousPlatform
}
~~~

## 2. Получите зависимости 38.3

Выполняйте команды из полной копии исходников. Для сборки нужны каталог `windows`, лицензии, исходники приложения, `FogOfWar-seal.svg`, тестовая сетка и восемь файлов из `Таверна`. Доступ к прежним релизам и GitHub не требуется.

~~~powershell
$work = Join-Path $env:TEMP ('FogOfWar-' + [guid]::NewGuid().ToString())
$packages = Join-Path $work 'packages'
& $python windows\upstream.py binary $packages
if ($LASTEXITCODE -ne 0) { throw 'Проверка пакетов Windows не прошла.' }
~~~

`windows/UPSTREAM.txt` содержит адреса поставщиков и SHA-256 встраиваемого CPython 3.12.10 x64, PySide6 Essentials и Shiboken6 6.12.1. Скрипт проверяет каждый архив до записи. Для автономной сборки укажите в `$packages` каталог с этими тремя файлами под исходными именами. Сборщик снова проверяет архивы и каждый файл из `windows/runtime.sha256`.

## 3. Соберите и проверьте ZIP

~~~powershell
$out = Join-Path $work 'FogOfWar-38.3-Windows-x64.zip'
& $python windows\build.py --packages $packages $out
if ($LASTEXITCODE -ne 0) { throw 'Сборка завершилась с ошибкой.' }
& $python -m zipfile -t $out
if ($LASTEXITCODE -ne 0) { throw 'ZIP повреждён.' }
Get-FileHash -LiteralPath $out -Algorithm SHA256
Expand-Archive -LiteralPath $out -DestinationPath (Join-Path $work 'check')
Start-Process -FilePath (Join-Path $work 'check\FogOfWar\FogOfWar.exe')
~~~

Для сборки из уже распакованного `runtime` проверенной версии 38.3 RC1 вместо команды с `--packages` выполните `& $python windows\build.py 'C:\Build\FogOfWar\runtime' $out`. Требуется новый выходной путь. Временные метки ZIP и PE могут различаться.

Zig компилирует `windows/launcher.c` и `windows/FogOfWar.rc`. Версия из `VERSION` задаёт номер EXE и версию приветствия. В ZIP попадают только перечисленные в сборщике и манифесте файлы. При обновлении зависимостей нужно повторить проверку лицензий и состава поставки до обновления контрольных сумм.

При каждой сборке `windows/seal.py` заново создаёт из `FogOfWar-seal.svg` прозрачный PNG для приветствия и ICO для EXE и окон. В ZIP включаются только два готовых изображения. Чтобы обновить их в рабочей папке для запуска из исходников после замены SVG, выполните `& $python windows\seal.py`. Храните все три файла вместе в исходниках.

Проверьте запуск без консоли. Откройте `Grid-test.png`, нажмите **«Предметы» → «Загрузить…»** и выберите `Стол.png` и `Бочка.webp` из «Таверны». Поставьте их на карту, сохраните и снова откройте сессию. Проверьте наличие `LICENSE`, `THIRD_PARTY_NOTICES`, каталога `licenses` и уведомлений внутри `runtime`.

## 4. Перед распространением

1. Сверьте права издателя на передачу графики и условия Microsoft для включённых DLL. Проверьте [перечень Visual Studio 2022](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution), применимое лицензионное соглашение и указания для Microsoft Distributable Code из `runtime/LICENSE.txt`. Сохраните подтверждения вне репозитория. Наличие DLL в пакете PyPI само по себе не подтверждает права издателя.
2. Обеспечьте получателям бесплатный доступ к полным соответствующим исходникам LGPL-компонентов на весь срок предоставления двоичной сборки. Рядом со ссылкой на ZIP разместите заметное уведомление об LGPL v3, ссылки на три проверенных архива исходников и их SHA-256. Условия и инструкции по замене находятся в `windows/NOTICE.txt`, в ZIP это `runtime/NOTICE.txt`.
3. Получите копии для размещения рядом со сборкой следующей командой. При использовании зеркала поддерживайте доступность исходников и обновляйте ссылки при перемещении файлов.

~~~powershell
& $python windows\upstream.py source (Join-Path $work 'sources')
if ($LASTEXITCODE -ne 0) { throw 'Проверка исходников не прошла.' }
~~~

Группа `source` содержит Qt Base, Qt Image Formats и Qt for Python (PySide6 и Shiboken6). Для повторной проверки доступности на серверах поставщиков выполните `& $python windows\upstream.py source` без каталога. Условия сетевого распространения изложены в разделе 6(d) GPL v3 и разделе 4 LGPL v3. Сборщик проверяет хеши при упаковке. Пользовательская копия позволяет заменять библиотеки без повторной сборки.

Перед коммитом проверьте `git diff --cached --name-status`. Храните личные карты, сессии, базы комментариев и ключи вне проекта. Готовые архивы не включайте в историю Git.
