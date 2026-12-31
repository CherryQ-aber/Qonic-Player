// Windows x64 GUI entry. No PATH probing, shell forwarding or temporary extraction.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <strsafe.h>

typedef int (__cdecl *PythonMain)(int, wchar_t **);

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show)
{
    static wchar_t image[32768], dll[32768], paths[32768], script[32768];
    DWORD size = GetModuleFileNameW(NULL, image, ARRAYSIZE(image));
    if (!size || size >= ARRAYSIZE(image))
        return 1;
    wchar_t *name = wcsrchr(image, L'\\');
    if (!name)
        return 1;
    BOOL recovery = _wcsicmp(name + 1, L"QonicRecovery.exe") == 0;
    BOOL updater = _wcsicmp(name + 1, L"QonicUpdater.exe") == 0;
    *name = L'\0';
    if (FAILED(StringCchPrintfW(dll, ARRAYSIZE(dll), L"%s\\player\\python314.dll", image)) ||
        FAILED(StringCchPrintfW(paths, ARRAYSIZE(paths), L"%s\\player\\python314._pth", image)) ||
        FAILED(StringCchPrintfW(script, ARRAYSIZE(script), updater ?
            L"%s\\app\\qonic_player\\updates\\worker.pyc" : L"%s\\app\\main.pyc", image)))
        return 1;
    *name = L'\\';

    // A presence signal only. Setup requests consent through the per-profile IPC server.
    HANDLE present = CreateMutexW(NULL, FALSE, updater ?
        L"Local\\CherryQStudio.QonicPlayer.Desktop.Updating" :
        L"Local\\CherryQStudio.QonicPlayer.Desktop.Running");
    SetDllDirectoryW(L"");
    HMODULE runtime = LoadLibraryExW(dll, NULL,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    PythonMain python = runtime ? (PythonMain)GetProcAddress(runtime, "Py_Main") : NULL;
    if (!python || GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES ||
        GetFileAttributesW(paths) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"播放器组件不完整，请解压整个压缩包后再运行。", L"Qonic Player", MB_ICONERROR);
        return 1;
    }

    int count = 0;
    wchar_t **args = CommandLineToArgvW(GetCommandLineW(), &count);
    wchar_t *argv[] = {image, L"-I", L"-B", L"-X", L"utf8", script, NULL, NULL, NULL};
    int argc = 6;
    if (updater) {
        /* The detached worker never consumes shell files or application flags. */
    } else if (recovery || (args && count == 2 && !wcscmp(args[1], L"--recovery"))) {
        argv[argc++] = L"--recovery";
    } else if (args && count == 3 &&
               (!wcscmp(args[1], L"--open-extension") || !wcscmp(args[1], L"--open-audio"))) {
        argv[argc++] = args[1];
        argv[argc++] = args[2];
    } else if (args && count == 2 && !wcscmp(args[1], L"--request-exit")) {
        argv[argc++] = args[1];
    } else if (!args || count != 1) {
        argv[argc++] = L"--invalid";
    }
    int result = python(argc, argv);
    if (args)
        LocalFree(args);
    if (present)
        CloseHandle(present);
    return result;
}
