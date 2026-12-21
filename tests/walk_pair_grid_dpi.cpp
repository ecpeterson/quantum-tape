// Flat immutable 128-bit word memory for the Verilator testbench.
// Addresses, directory lookups and all detector calculations are in RTL.
#include "svdpi.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static const uint8_t *words;
static size_t length;

extern "C" int grid_open(const char *name) {
    int fd = open(name, O_RDONLY);
    if (fd < 0) return 0;
    struct stat statbuf;
    if (fstat(fd, &statbuf) || statbuf.st_size <= 0 || statbuf.st_size % 16) {
        close(fd);
        return 0;
    }
    void *base = mmap(nullptr, statbuf.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (base == MAP_FAILED) return 0;
    words = static_cast<const uint8_t *>(base);
    length = static_cast<size_t>(statbuf.st_size) / 16;
    return 1;
}

extern "C" void grid_read(unsigned int address, svBitVecVal *value) {
    if (address >= length) {
        std::fprintf(stderr, "geometry address %u outside %zu words\n", address, length);
        std::exit(EXIT_FAILURE);
    }
    const auto *p = words + static_cast<size_t>(address) * 16;
    for (unsigned i = 0; i < 4; i++, p += 4) {
        value[i] = uint32_t(p[0]) | uint32_t(p[1]) << 8 |
                   uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
    }
}
