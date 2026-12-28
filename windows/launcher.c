// Windows GUI entry point. The Qt event loop stays in FogOfWar.exe.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shobjidl.h>
#include <wchar.h>

typedef int (__cdecl *PythonMain)(int, wchar_t **);

static int startup_error(void)
{
    MessageBoxW(NULL,
        L"Не удалось запустить приложение. Распакуйте весь ZIP в отдельную папку. "
        L"Оставьте папки app и runtime рядом с FogOfWar.exe.",
        L"Туман войны", MB_OK | MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show)
{
    // A shortcut's working directory can be anywhere, including another drive.
    static wchar_t exe[32768], runtime[32768], library[32768], script[32768];
    DWORD length = GetModuleFileNameW(NULL, exe, ARRAYSIZE(exe));
    if (!length || length >= ARRAYSIZE(exe))
        return startup_error();
    const wchar_t *slash = wcsrchr(exe, L'\\');
    if (!slash)
        return startup_error();
    size_t base = slash - exe + 1;
    if (base + ARRAYSIZE(L"runtime\\python312.dll") > ARRAYSIZE(library))
        return startup_error();
    wmemcpy(runtime, exe, base);
    wcscpy(runtime + base, L"runtime");
    wmemcpy(library, exe, base);
    wcscpy(library + base, L"runtime\\python312.dll");
    wmemcpy(script, exe, base);
    wcscpy(script + base, L"app\\main.py");

    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES ||
        !SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS) ||
        !AddDllDirectory(runtime))
        return startup_error();

    HMODULE python = LoadLibraryExW(library, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                                LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (!python)
        return startup_error();
    PythonMain run = (PythonMain)GetProcAddress(python, "Py_Main");
    if (!run)
        return startup_error();

    SetCurrentProcessExplicitAppUserModelID(L"FogOfWar.Desktop");
    wchar_t *args[] = {exe, L"-I", L"-B", script, NULL};
    int status = run(4, args);
    return status == 0 ? 0 : startup_error();
}
