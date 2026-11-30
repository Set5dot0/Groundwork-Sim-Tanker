#define _GNU_SOURCE
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define TRAILER_SIZE 0x238
#define MACHINE_SIZE 0x620
#define TRAILER_KIND 0x230
#define MACHINE_KIND 0x616
#define HITCH_MODE 0x232

enum TrailerKind { LOW_LOADER, PLATFORM, FUEL, GENERATOR };
enum MachineKind { TT_66 = 10, PICKUP = 11, TT_44C = 16, TT_64 = 18 };
struct TrailerList { size_t capacity; unsigned char *items; size_t count; };

typedef void (__attribute__((ms_abi)) *SocketFn)(float *, const void *, unsigned);
typedef unsigned char (__attribute__((ms_abi)) *HitchFn)(void *, size_t, void *, size_t);
typedef unsigned char (__attribute__((ms_abi)) *HintFn)(void *, const void *, unsigned);
typedef void (__attribute__((ms_abi)) *RestoreFn)(void *, size_t, const void *, size_t);
extern float native_hitch_drive_gate(const void *entry, void *trailer, const void *machine);

static void require(int condition, const char *message) {
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", message);
        exit(EXIT_FAILURE);
    }
}

static uint64_t load_u64(const void *source) {
    uint64_t value;
    memcpy(&value, source, sizeof value);
    return value;
}

static void set_float(void *target, float value) {
    memcpy(target, &value, sizeof value);
}

static float load_float(const void *source) {
    float value;
    memcpy(&value, source, sizeof value);
    return value;
}

static unsigned char *map_native_fixture(const char *path) {
    int fd = open(path, O_RDONLY);
    require(fd >= 0, "open verified Groundwork fixture");
    /* Keep the native data tables' absolute pointers valid. */
    unsigned char *image = mmap((void *)0x140000000ull, 0xc8d6000,
                                PROT_READ | PROT_WRITE | PROT_EXEC,
                                MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    require(image != MAP_FAILED, "map at the native PE image address");
    require(pread(fd, image + 0x1000, 0x97e03bb, 0x400) == 0x97e03bb, "read native code");
    require(pread(fd, image + 0x97e2000, 0x30abeda, 0x97e0800) == 0x30abeda, "read native tables");
    require(pread(fd, image + 0xc88e000, 0x44e00, 0xc88c800) == 0x44e00, "read native data");
    close(fd);
    return image;
}

static float __attribute__((ms_abi)) wrap_sin(float x) { return sinf(x); }
static float __attribute__((ms_abi)) wrap_cos(float x) { return cosf(x); }
static float __attribute__((ms_abi)) wrap_atan2(float y, float x) { return atan2f(y, x); }
static float __attribute__((ms_abi)) wrap_hypot(float x, float y) { return hypotf(x, y); }
static float __attribute__((ms_abi)) wrap_sqrt(float x) { return sqrtf(x); }
static float __attribute__((ms_abi)) wrap_fma(float x, float y, float z) { return fmaf(x, y, z); }
static int __attribute__((ms_abi)) wrap_compare(const void *a, const void *b, size_t count) {
    return memcmp(a, b, count);
}
static void * __attribute__((ms_abi)) wrap_copy(void *target, const void *source, size_t count) {
    return memcpy(target, source, count);
}
static void * __attribute__((ms_abi)) wrap_move(void *target, const void *source, size_t count) {
    return memmove(target, source, count);
}
static void * __attribute__((ms_abi)) wrap_heap(void) {
    return (void *)1;
}
static void * __attribute__((ms_abi)) wrap_allocate(void *heap, unsigned flags, size_t count) {
    (void)heap;
    (void)flags;
    return calloc(1, count);
}
static int __attribute__((ms_abi)) wrap_free(void *heap, unsigned flags, void *pointer) {
    (void)heap;
    (void)flags;
    free(pointer);
    return 1;
}

static void bind_fixture_imports(unsigned char *image) {
    const struct { uint32_t rva; const void *function; } imports[] = {
        {0x97e2418, wrap_sin}, {0x97e2568, wrap_cos}, {0x97e24a8, wrap_atan2},
        {0x97e24a0, wrap_hypot}, {0x97e2548, wrap_sqrt}, {0x97e24c0, wrap_fma},
        {0x97e2310, wrap_compare}, {0x97e2300, wrap_copy}, {0x97e2320, wrap_move},
        {0x97e2c00, wrap_heap}, {0x97e2be8, wrap_allocate}, {0x97e2bf8, wrap_free},
    };
    for (size_t i = 0; i < sizeof imports / sizeof imports[0]; ++i)
        memcpy(image + imports[i].rva, &imports[i].function, sizeof imports[i].function);
    const uint32_t drive_stop = 0x7888b89;
    require(!memcmp(image + drive_stop, "\xf3\x0f\x10\x0d", 4), "native movement gate endpoint");
    image[drive_stop] = 0xc3;
}

static void setup_machine(unsigned char *machine, enum MachineKind kind) {
    memset(machine, 0, MACHINE_SIZE);
    machine[MACHINE_KIND] = kind;
    machine[0x607] = 1;  /* Parking brake for lock or release. */
}

static void setup_trailer(const unsigned char *image, unsigned char *trailer,
                          const unsigned char *machine, enum TrailerKind kind) {
    memset(trailer, 0, TRAILER_SIZE);
    trailer[TRAILER_KIND] = kind;
    set_float(trailer + 0x184, 1.0f);
    set_float(trailer + 0x1b8, 1.0f);
    set_float(trailer + 0x21c, kind == FUEL ? 25000.0f : 0.0f);
    _Alignas(16) float socket[8] = {0};
    SocketFn find_socket = (SocketFn)(image + 0x788c120);
    find_socket(socket, machine, kind);
    const float *config = (const float *)(uintptr_t)load_u64(image + 0xb336e10 + 8 * kind);
    for (size_t axis = 0; axis < 3; ++axis) {
        const float position = socket[axis] - config[0x30 / 4 + axis];
        set_float(trailer + 0x1bc + 4 * axis, position);
        set_float(trailer + 0x188 + 4 * axis, position);
        set_float(trailer + 0x1d4 + 4 * axis, position);
    }
}

static void check_single(const unsigned char *image, enum MachineKind machine_kind,
                         enum TrailerKind trailer_kind, int eligible, int stock) {
    unsigned char machine[MACHINE_SIZE];
    unsigned char trailer[TRAILER_SIZE];
    setup_machine(machine, machine_kind);
    setup_trailer(image, trailer, machine, trailer_kind);
    struct TrailerList list = {1, trailer, 1};
    HintFn hint = (HintFn)(image + 0x7886c50);
    HitchFn hitch = (HitchFn)(image + 0x7885f80);
    RestoreFn restore = (RestoreFn)(image + 0x7887020);

    require((hint(&list, machine, trailer_kind) != 0) == eligible, "native hitch selection");
    hitch(&list, 0, machine, 1);
    require((load_u64(trailer) == 1) == eligible, "native hitch ownership");
    if (!eligible) return;

    require(trailer[HITCH_MODE] == 2, "native G action locks a lined-up hitch");
    restore(trailer, 1, machine, 1);
    require(load_u64(trailer) == 1 && trailer[HITCH_MODE] == 2,
            "restoring the trailer preserves the coupled owner");
    if (trailer_kind == FUEL)
        require(load_float(trailer + 0x21c) == (stock ? 4000.0f : 25000.0f),
                "restore preserves the correct installed fuel capacity");
    float controls = native_hitch_drive_gate(image + 0x7888a32, trailer, machine);
    require(load_u64(trailer) == 1 && controls > 0.0f, "trailer accepts drive controls from its owner");
    hitch(&list, 0, machine, 1);
    require(load_u64(trailer) == 0 && trailer[HITCH_MODE] == 0, "second G action releases the hitch");
}

static void check_mixed(const unsigned char *image, enum MachineKind kind, int stock) {
    unsigned char machine[MACHINE_SIZE];
    unsigned char trailers[2 * TRAILER_SIZE];
    setup_machine(machine, kind);
    setup_trailer(image, trailers, machine, GENERATOR);
    setup_trailer(image, trailers + TRAILER_SIZE, machine, FUEL);
    struct TrailerList list = {2, trailers, 2};
    HitchFn hitch = (HitchFn)(image + 0x7885f80);
    hitch(&list, 0, machine, 1);
    require((load_u64(trailers) == 1) == (kind == PICKUP),
            "generator remains attached only to a pickup");
    require((load_u64(trailers + TRAILER_SIZE) == 1) == (kind == TT_64 && !stock),
            "tractor's G action selects the fuel tanker in a mixed yard");
}

int main(int argc, char **argv) {
    if (argc != 2 && (argc != 3 || strcmp(argv[2], "--stock"))) {
        fprintf(stderr, "Usage: %s game.exe [--stock]\n", argv[0]);
        return EXIT_FAILURE;
    }
    int stock = argc == 3;
    unsigned char *image = map_native_fixture(argv[1]);
    bind_fixture_imports(image);
    check_single(image, TT_64, LOW_LOADER, 1, stock);
    check_single(image, TT_64, PLATFORM, 1, stock);
    check_single(image, PICKUP, GENERATOR, 1, stock);
    check_single(image, TT_64, FUEL, !stock, stock);
    check_single(image, TT_44C, FUEL, !stock, stock);
    check_single(image, TT_66, FUEL, !stock, stock);
    check_single(image, PICKUP, FUEL, stock, stock);
    check_mixed(image, TT_64, stock);
    check_mixed(image, PICKUP, stock);
    puts("Native G action, fifth-wheel eligibility, mixed trailers, restored ownership and drive-control routing passed.");
    return EXIT_SUCCESS;
}
