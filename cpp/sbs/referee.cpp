#include "session.hpp"
#include <cstdio>
#include <iostream>

#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif

namespace {

using namespace astra;

FILE* isolate_stdout() {
    // Plugins use both stdio and iostreams for diagnostics.
    std::fflush(stdout);
#ifdef _WIN32
    const int output = _dup(_fileno(stdout));
    if (output < 0 || _dup2(_fileno(stderr), _fileno(stdout)) < 0) return nullptr;
    return _fdopen(output, "wb");
#else
    const int output = dup(STDOUT_FILENO);
    if (output < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return nullptr;
    return fdopen(output, "w");
#endif
}

Json parse(std::string_view line) {
    using Event = Json::parse_event_t;
    std::array<std::set<std::string>, 9> keys;
    return Json::parse(line, [&](int depth, Event event, Json& value) {
        require(depth >= 0 && depth < 8, "request nesting too deep");
        if (event == Event::object_start) keys[depth + 1].clear();
        if (event == Event::key)
            require(keys[depth].insert(value.get<std::string>()).second, "duplicate field");
        return true;
    });
}

void serve(Worker& worker, FILE* stream) {
    std::array<char, 16384> line;
    while (true) {
        std::cin.getline(line.data(), line.size());
        const auto n = std::cin.gcount();
        if (std::cin.bad() || (std::cin.eof() && n == 0)) return;
        Json result;
        try {
            if (std::cin.fail()) {
                std::cin.clear();
                std::cin.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
                throw std::runtime_error("request too long");
            }
            const std::string_view input(line.data(), n - (std::cin.eof() ? 0 : 1));
            require(input.find('\0') == input.npos, "invalid request");
            result = worker.call(parse(input));
        } catch (const Json::exception&) {
            result = {{"ok", false}, {"error", "invalid JSON request"}};
        } catch (const std::exception& e) {
            std::cerr << e.what() << '\n';
            result = {{"ok", false}, {"error", e.what()}};
        }
        const auto row = result.dump(-1, ' ', false, Json::error_handler_t::replace);
        if (std::fprintf(stream, "%s\n", row.c_str()) < 0 || std::fflush(stream)) return;
    }
}

} // namespace

int main(int argc, char**) {
    using namespace astra;
    try {
        require(argc == 1, "usage: astra_sbs (JSONL on stdin)");
        std::unique_ptr<FILE, decltype(&std::fclose)> protocol(isolate_stdout(), std::fclose);
        require(bool(protocol), "cannot reserve protocol channel");
        init_runtime();
        Worker worker(fs::path(u8"" ASTRA_CATALOG));
        serve(worker, protocol.get());
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "astra_sbs: " << e.what() << '\n';
        return 2;
    }
}
