/* Icarus simulation model of a flat little-endian 128-bit ROM.
 * The RTL computes every address. No detector or circuit logic is here.
 */
#include <vpi_user.h>

#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static const uint8_t *memory;
static size_t count;

static int load_image(void)
{
    const char *path = NULL;
    s_vpi_vlog_info info;
    vpi_get_vlog_info(&info);
    for (int i = 1; i < info.argc; ++i)
        if (strncmp(info.argv[i], "+GRID_ROM=", 10) == 0)
            path = info.argv[i] + 10;
    if (!path)
        return 0;

    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return 0;
    struct stat st;
    if (fstat(fd, &st) != 0 || st.st_size <= 0 || st.st_size % 16 != 0) {
        close(fd);
        return 0;
    }
    void *base = mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (base == MAP_FAILED)
        return 0;
    memory = base;
    count = st.st_size / 16;
    return 1;
}

static PLI_INT32 fail(const char *message)
{
    vpi_printf("grid ROM: %s\n", message);
    vpip_set_return_value(1);
    vpi_control(vpiFinish, 1);
    return 0;
}

static PLI_INT32 read_word(PLI_BYTE8 *unused)
{
    (void)unused;
    if (!memory && !load_image())
        return fail("cannot map +GRID_ROM=<path>");
    vpiHandle call = vpi_handle(vpiSysTfCall, NULL);
    vpiHandle it = vpi_iterate(vpiArgument, call);
    if (!it)
        return fail("missing address");
    vpiHandle arg = vpi_scan(it);
    vpi_free_object(it);
    s_vpi_value addr = {.format = vpiVectorVal};
    vpi_get_value(arg, &addr);
    uint32_t index = addr.value.vector[0].aval;
    s_vpi_vecval bits[4] = {{0}};
    if (addr.value.vector[0].bval != 0) {
        /* An unknown address during reset propagates X as with an SV array. */
        for (unsigned i = 0; i < 4; ++i)
            bits[i].aval = bits[i].bval = -1;
    } else {
        if (index >= count)
            return fail("word address outside the image");
        const uint8_t *p = memory + (size_t)index * 16;
        for (unsigned i = 0; i < 4; ++i, p += 4)
            bits[i].aval = (uint32_t)p[0] | (uint32_t)p[1] << 8 |
                           (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
    }
    s_vpi_value data = {.format = vpiVectorVal, .value.vector = bits};
    vpi_put_value(call, &data, NULL, vpiNoDelay);
    return 0;
}

static PLI_INT32 word_size(PLI_BYTE8 *unused)
{
    (void)unused;
    return 128;
}

static void register_rom(void)
{
    s_vpi_systf_data f = {
        .type = vpiSysFunc, .sysfunctype = vpiSizedFunc, .tfname = "$grid_read",
        .calltf = read_word, .sizetf = word_size
    };
    vpi_register_systf(&f);
}

void (*vlog_startup_routines[])(void) = {register_rom, NULL};
