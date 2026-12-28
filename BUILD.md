# Сборка «Тумана войны» для Windows x64

Скрипт `windows/build.py` собирает графический загрузчик `FogOfWar.exe` и упаковывает его вместе с исходниками приложения, готовыми библиотеками и лицензиями. Для запуска готовой сборки установка Python не требуется.

На компьютере для запуска нужны библиотеки **Microsoft Visual C++ Redistributable v14 (x64)**. Если подходящий пакет x64 уже установлен, этот шаг можно пропустить. Иначе скачайте актуальный `vc_redist.x64.exe` со [страницы Microsoft](https://learn.microsoft.com/ru-ru/cpp/windows/latest-supported-vc-redist?view=msvc-170). Состав проверен для пакета версии 14.52.37025.0. Минимальную совместимую версию не определяли. Установщик, DLL Visual C++ и системные DLL Windows в ZIP не включаются.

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

Сборщик берёт из пакетов только файлы, перечисленные в `windows/runtime.sha256`. Для этого варианта 38.3 в списке 160 файлов. Из него исключены все 19 копий DLL Visual C++ из корня `runtime`, `PySide6` и `shiboken6`. Сохраняйте этот отбор и при сборке из старого каталога `runtime`. Не копируйте каталог целиком. В исходных метаданных `.dist-info/RECORD` сохраняются имена файлов полных пакетов поставщиков.

## 3. Соберите и проверьте ZIP

~~~powershell
$out = Join-Path $work 'FogOfWar-38.3-External-VC-Test-Windows-x64.zip'
& $python windows\build.py --packages $packages $out
if ($LASTEXITCODE -ne 0) { throw 'Сборка завершилась с ошибкой.' }
& $python -m zipfile -t $out
if ($LASTEXITCODE -ne 0) { throw 'ZIP повреждён.' }
Get-FileHash -LiteralPath $out -Algorithm SHA256
$check = Join-Path $work 'check'
Expand-Archive -LiteralPath $out -DestinationPath $check
$excluded = Get-ChildItem -LiteralPath $check -File -Recurse | Where-Object {
    $_.Name -match '^(concrt|msvcp|vcamp|vccorlib|vcomp|vcruntime)140.*\.dll$|^(api-ms-win-|ext-ms-win-).*\.dll$|^ucrtbase\.dll$|^vc[_-]?redist.*\.exe$' -or
    ($_.Extension -eq '.dll' -and $_.VersionInfo.CompanyName -match 'Microsoft')
}
if ($excluded) { throw "Найдены лишние файлы в ZIP $($excluded.FullName -join ', ')" }
Start-Process -FilePath (Join-Path $work 'check\FogOfWar\FogOfWar.exe')
~~~

Для сборки из уже распакованного `runtime` проверенной версии 38.3 RC1 вместо команды с `--packages` выполните `& $python windows\build.py 'C:\Build\FogOfWar\runtime' $out`. Требуется новый выходной путь. Временные метки ZIP и PE могут различаться.

Zig компилирует `windows/launcher.c` и `windows/FogOfWar.rc`. Версия из `VERSION` задаёт номер EXE и версию приветствия. В ZIP попадают только перечисленные в сборщике и манифесте файлы. При обновлении зависимостей нужно повторить проверку лицензий и состава поставки до обновления контрольных сумм.

При каждой сборке `windows/seal.py` заново создаёт из `FogOfWar-seal.svg` прозрачный PNG для приветствия и ICO для EXE и окон. В ZIP включаются только два готовых изображения. Чтобы обновить их в рабочей папке для запуска из исходников после замены SVG, выполните `& $python windows\seal.py`. Храните все три файла вместе в исходниках.

Проверьте запуск без консоли. Откройте `Grid-test.png`, нажмите **«Предметы» → «Загрузить…»** и выберите `Стол.png` и `Бочка.webp` из «Таверны». Поставьте их на карту, сохраните и снова откройте сессию. Проверьте наличие `LICENSE`, `THIRD_PARTY_NOTICES`, каталога `licenses` и уведомлений внутри `runtime`.

### Проверка на чистой Windows x64

1. Используйте свежую виртуальную машину или отдельный тестовый компьютер без установленного пакета Visual C++ v14 x64. Не удаляйте системные библиотеки или пакеты с рабочего компьютера. Распакуйте тестовый ZIP в новую папку. Тестируйте без установки средств разработки.
2. До установки пакета запустите `FogOfWar.exe`. Запишите результат и точный текст ошибки. Загрузчик может показать только «Не удалось запустить приложение». Если имя DLL не указано, проверьте события загрузки в Process Monitor для `FogOfWar.exe`. Учитывайте, что после неудачного поиска в одном каталоге загрузка из другого может пройти успешно.
3. Установите актуальный пакет **X64** с официальной страницы выше. Если установщик попросит, перезагрузитесь. Запустите тот же EXE из той же папки. Запишите версию пакета и результат повторного запуска.
4. При каждом успешном запуске нажмите **«Открыть PNG…»**, выберите `Grid-test.png`, откройте часть карты и нажмите **«Сохранить»**. Сохраните `.fow` в доступную для записи папку. Перезапустите приложение и выберите **«Открыть сессию»**. Проверьте восстановление тумана. Окно игроков должно остаться закрытым.

## 4. Перед распространением

1. Сверьте права издателя на передачу графики и проверьте отсутствие DLL Microsoft и установщика в ZIP. Если состав изменится, отдельно проверьте условия распространения добавленных файлов. Наличие DLL в пакете PyPI само по себе не подтверждает права издателя.
2. Обеспечьте получателям бесплатный доступ к полным соответствующим исходникам LGPL-компонентов на весь срок предоставления двоичной сборки. Рядом со ссылкой на ZIP разместите заметное уведомление об LGPL v3, ссылки на три проверенных архива исходников и их SHA-256. Условия и инструкции по замене находятся в `windows/NOTICE.txt`, в ZIP это `runtime/NOTICE.txt`.
3. Получите копии для размещения рядом со сборкой следующей командой. При использовании зеркала поддерживайте доступность исходников и обновляйте ссылки при перемещении файлов.

~~~powershell
& $python windows\upstream.py source (Join-Path $work 'sources')
if ($LASTEXITCODE -ne 0) { throw 'Проверка исходников не прошла.' }
~~~

Группа `source` содержит Qt Base, Qt Image Formats и Qt for Python (PySide6 и Shiboken6). Для повторной проверки доступности на серверах поставщиков выполните `& $python windows\upstream.py source` без каталога. Условия сетевого распространения изложены в разделе 6(d) GPL v3 и разделе 4 LGPL v3. Сборщик проверяет хеши при упаковке. Пользовательская копия позволяет заменять библиотеки без повторной сборки.

Перед коммитом проверьте `git diff --cached --name-status`. Храните личные карты, сессии, базы комментариев и ключи вне проекта. Готовые архивы не включайте в историю Git.
