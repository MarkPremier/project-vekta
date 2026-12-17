/*
 * Killzone 1 HD -- the per-thread CPU and process memory parts of perf.cpp,
 * on Linux and Windows, in a header so tools/tests/test_perf_threads.cpp
 * checks them with no game (built for Linux, and for Windows under Wine by
 * tools/wine-host-tests.sh).
 *
 *   Linux:   /proc/self/task/<tid>/stat (utime + stime), /proc/self/status
 *            (VmRSS, VmHWM, Threads), /proc/self/fd
 *   Windows: the process's threads from a Toolhelp32 snapshot, GetThreadTimes
 *            (kernel + user), names from GetThreadDescription (Windows 10 1607
 *            and later, looked up at run time; the runtime names its threads
 *            with SetThreadDescription, patch 3029); the working set and its
 *            peak (GetProcessMemoryInfo) for RSS, and open handles
 *            (GetProcessHandleCount) in place of descriptors. GetThreadTimes
 *            counts in scheduler ticks, so a window of a few seconds is coarse
 *            to a percent or so. ASSUMPTION: the tick is the default 15.6 ms,
 *            finer while a timer resolution is raised (timeBeginPeriod); not
 *            measured on Windows.
 */
#ifndef KZ_PERF_THREADS_H
#define KZ_PERF_THREADS_H
#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>
#ifdef __linux__
#include <dirent.h>
#include <unistd.h>
#elif defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#include <tlhelp32.h>
#endif

namespace kz_perf {

struct Cpu { int tid; std::string name; double secs; };

/* one /proc/<pid>/task/<tid>/stat: "tid (comm) state ..." -- comm may hold
 * spaces and parentheses; utime and stime are fields 14 and 15, in ticks of hz */
inline bool parse_task_stat(const char* buf, double hz, Cpu* out)
{
    const char* l = strchr(buf, '(');
    const char* r = strrchr(buf, ')');
    if (!l || !r || r < l || !r[1]) return false;
    unsigned long ut = 0, st = 0;
    /* after ") ": state, then fields 4..13 */
    if (sscanf(r + 2, "%*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %lu %lu", &ut, &st) != 2) return false;
    *out = {atoi(buf), std::string(l + 1, r), (ut + st) / hz};
    return true;
}

/* the "thread CPU" line's list: each thread's CPU over secs of wall time, the
 * busiest first, at most 10, none under 1 %; threads born in the window count
 * from 0. Empty when nothing reached 1 %. */
inline std::string thread_cpu_line(const std::vector<Cpu>& before, const std::vector<Cpu>& now, double secs)
{
    std::vector<std::pair<double, const Cpu*>> busy;
    for (const Cpu& c : now) {
        double b = 0;
        for (const Cpu& o : before) if (o.tid == c.tid) { b = o.secs; break; }
        busy.push_back({(c.secs - b) / secs * 100.0, &c});
    }
    std::stable_sort(busy.begin(), busy.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    std::string th;
    char buf[160];
    for (size_t i = 0; i < busy.size() && i < 10 && busy[i].first >= 1.0; i++) {
        snprintf(buf, sizeof buf, "%s%s/%d %.1f%%", i ? ", " : "", busy[i].second->name.c_str(), busy[i].second->tid,
                 busy[i].first);
        th += buf;
    }
    return th;
}

#ifdef __linux__
inline std::vector<Cpu> thread_cpu()
{
    std::vector<Cpu> v;
    static const double hz = (double)sysconf(_SC_CLK_TCK);
    DIR* d = opendir("/proc/self/task");
    if (!d) return v;
    while (dirent* e = readdir(d)) {
        if (e->d_name[0] == '.') continue;
        char path[300], buf[1024];
        snprintf(path, sizeof path, "/proc/self/task/%s/stat", e->d_name);
        FILE* f = fopen(path, "r");
        if (!f) continue;
        const size_t n = fread(buf, 1, sizeof buf - 1, f);
        fclose(f);
        buf[n] = 0;
        Cpu c;
        if (parse_task_stat(buf, hz, &c)) v.push_back(c);
    }
    closedir(d);
    return v;
}

/* VmRSS, VmHWM (kB), Threads; the open descriptors */
inline void mem(long* rss, long* hwm, long* threads, long* fds)
{
    *rss = *hwm = *threads = *fds = 0;
    if (FILE* f = fopen("/proc/self/status", "r")) {
        char line[256];
        while (fgets(line, sizeof line, f)) {
            sscanf(line, "VmRSS: %ld", rss);
            sscanf(line, "VmHWM: %ld", hwm);
            sscanf(line, "Threads: %ld", threads);
        }
        fclose(f);
    }
    if (DIR* d = opendir("/proc/self/fd")) {
        while (dirent* e = readdir(d)) if (e->d_name[0] != '.') (*fds)++;
        closedir(d);
    }
}
#elif defined(_WIN32)
/* a thread's description in UTF-8, "" when it has none or the system lacks the call */
inline std::string win_thread_name(HANDLE h)
{
    typedef HRESULT (WINAPI *get_desc_fn)(HANDLE, PWSTR*);
    static get_desc_fn get_desc = [] {
        get_desc_fn f = nullptr;
        HMODULE k = GetModuleHandleA("kernelbase.dll");
        if (k) f = (get_desc_fn)(void*)GetProcAddress(k, "GetThreadDescription");
        if (!f && (k = GetModuleHandleA("kernel32.dll"))) f = (get_desc_fn)(void*)GetProcAddress(k, "GetThreadDescription");
        return f;
    }();
    char out[128] = "";
    PWSTR w = nullptr;
    if (get_desc && SUCCEEDED(get_desc(h, &w)) && w) {
        if (!WideCharToMultiByte(CP_UTF8, 0, w, -1, out, sizeof out, nullptr, nullptr)) out[0] = 0;
        LocalFree(w);
    }
    return out;
}

inline double filetime_secs(const FILETIME& t)
{
    return (double)(((unsigned long long)t.dwHighDateTime << 32) | t.dwLowDateTime) * 1e-7;
}

/* calls f(thread id) for each thread of this process in a Toolhelp32 snapshot */
template <class F> inline void each_thread(F f)
{
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (s == INVALID_HANDLE_VALUE) return;
    const DWORD pid = GetCurrentProcessId();
    THREADENTRY32 e;
    e.dwSize = sizeof e;
    for (BOOL ok = Thread32First(s, &e); ok; e.dwSize = sizeof e, ok = Thread32Next(s, &e))
        if (e.dwSize >= offsetof(THREADENTRY32, th32OwnerProcessID) + sizeof e.th32OwnerProcessID &&
            e.th32OwnerProcessID == pid) f(e.th32ThreadID);
    CloseHandle(s);
}

/* the threads of this process */
inline std::vector<Cpu> thread_cpu()
{
    std::vector<Cpu> v;
    each_thread([&](DWORD id) {
        HANDLE h = OpenThread(THREAD_QUERY_LIMITED_INFORMATION, FALSE, id);
        if (!h) return;   /* it exited after the snapshot */
        FILETIME c, x, k, u;
        if (GetThreadTimes(h, &c, &x, &k, &u)) {
            std::string name = win_thread_name(h);
            v.push_back({(int)id, name.empty() ? "thread" : name, filetime_secs(k) + filetime_secs(u)});
        }
        CloseHandle(h);
    });
    return v;
}

/* the working set and its peak (kB), the threads, the open handles */
inline void mem(long* rss, long* hwm, long* threads, long* fds)
{
    *rss = *hwm = *threads = *fds = 0;
    PROCESS_MEMORY_COUNTERS pm;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pm, sizeof pm)) {
        *rss = (long)(pm.WorkingSetSize / 1024);
        *hwm = (long)(pm.PeakWorkingSetSize / 1024);
    }
    each_thread([&](DWORD) { (*threads)++; });   /* a count only: no OpenThread per thread */
    DWORD hc = 0;
    if (GetProcessHandleCount(GetCurrentProcess(), &hc)) *fds = (long)hc;
}
#else
inline std::vector<Cpu> thread_cpu() { return {}; }
inline void mem(long* rss, long* hwm, long* threads, long* fds) { *rss = *hwm = *threads = *fds = 0; }
#endif

}  // namespace kz_perf
#endif
