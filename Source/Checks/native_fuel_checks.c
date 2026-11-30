#define _GNU_SOURCE
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define TRAILER_SIZE 0x238
#define FUEL_OFFSET 0x21c
#define KIND_OFFSET 0x230
#define FUEL_TRAILER 2
#define GENERATOR_TRAILER 3

static void check(int passed, const char *message) {
    if (!passed) {
        fprintf(stderr, "FAIL: %s\n", message);
        exit(EXIT_FAILURE);
    }
}

static uint32_t word_at(const void *p) {
    uint32_t value;
    memcpy(&value, p, sizeof value);
    return value;
}

static uint16_t short_at(const void *p) {
    uint16_t value;
    memcpy(&value, p, sizeof value);
    return value;
}

static float float_at(const void *p) {
    float value;
    memcpy(&value, p, sizeof value);
    return value;
}

static void store_float(void *p, float value) {
    memcpy(p, &value, sizeof value);
}

static void store_size(void *p, size_t value) {
    memcpy(p, &value, sizeof value);
}

static void store_pointer(void *p, const void *value) {
    memcpy(p, &value, sizeof value);
}

static unsigned char *map_image(const char *path) {
    int fd = open(path, O_RDONLY);
    check(fd >= 0, "open fixture");
    struct stat status;
    check(fstat(fd, &status) == 0, "stat fixture");
    size_t file_size = (size_t)status.st_size;
    check(file_size >= 0x400, "PE header length");
    const unsigned char *file = mmap(NULL, file_size, PROT_READ, MAP_PRIVATE, fd, 0);
    check(file != MAP_FAILED, "map fixture");
    close(fd);
    uint32_t pe = word_at(file + 0x3c);
    check(pe <= 0x300 && !memcmp(file, "MZ", 2) && !memcmp(file + pe, "PE\0\0", 4),
          "fixture is PE");
    check(short_at(file + pe + 4) == 0x8664, "fixture is Windows x64");
    uint16_t sections = short_at(file + pe + 6);
    uint16_t optional_size = short_at(file + pe + 20);
    check(optional_size >= 64, "PE optional header");
    uint32_t section_table = pe + 24 + optional_size;
    check(section_table + 40 * sections <= 0x400, "PE section table");
    size_t image_size = word_at(file + pe + 24 + 56);
    check(image_size > 0x0c88e000 && image_size < 0x20000000, "fixture image size");
    unsigned char *image = mmap(NULL, image_size, PROT_READ | PROT_WRITE | PROT_EXEC,
                                MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    check(image != MAP_FAILED, "allocate fixture image");

    for (uint16_t i = 0; i < sections; ++i) {
        const unsigned char *header = file + section_table + 40 * i;
        uint32_t rva = word_at(header + 12);
        uint32_t count = word_at(header + 16);
        uint32_t offset = word_at(header + 20);
        check((size_t)rva + count <= image_size && (size_t)offset + count <= file_size,
              "PE section bounds");
        memcpy(image + rva, file + offset, count);
    }
    munmap((void *)file, file_size);
    return image;
}

extern void native_paid_fill(const void *entry, void *trailer, float requested);
extern void native_transfer(const void *entry, void *target, void *source, float requested);
extern void native_machine_transfer(const void *entry, void *target, void *source, float requested);
extern void native_save_clamp(const void *entry, void *trailer, const void *mask, const void *finite);
extern float native_hud_fraction(const void *entry, const void *trailer);
typedef void (__attribute__((ms_abi)) *pump_search_fn)(void *, const void *, const void *, size_t);
typedef void (__attribute__((ms_abi)) *pump_quote_fn)(void *, const void *, const void *, size_t, const void *);
typedef void *(__attribute__((ms_abi)) *saved_float_fn)(void *, void *, uint8_t, uint8_t);

static float __attribute__((ms_abi)) native_hypot(float x, float y) {
    return hypotf(x, y);
}

static float __attribute__((ms_abi)) native_ceil(float x) {
    return ceilf(x);
}

static void stop_at(unsigned char *image, uint32_t rva, const void *before, size_t size,
                    const void *after, size_t after_size) {
    check(after_size <= size && !memcmp(image + rva, before, size), "expected endpoint bytes");
    memcpy(image + rva, after, after_size);
}

static void check_capacity_sites(unsigned char *image, float expected) {
    const uint32_t displacements[] = {
        0x4b430e5, 0x4d4550d, 0x4d4560d, 0x4d45ea8, 0x7501d43,
        0x7501d86, 0x7502927, 0x75040dc, 0x76d344d, 0x76d349e,
    };
    const uint32_t unrelated_displacement = 0x7576dc5;
    const uint32_t trailer_configuration[] = {0x9f61830, 0xa1a1114, 0xb1dcc84, 0xb336a90};
    uint32_t shared_rva = 0x9e0a6a0;
    uint32_t observed = 0;
    check(float_at(image + shared_rva) == 4000.0f, "shared stock 4000 literal is preserved");
    check(unrelated_displacement + 4 + (int32_t)word_at(image + unrelated_displacement) == shared_rva,
          "unrelated code still references the stock literal");

    for (size_t i = 0; i < ARRAY_SIZE(displacements); ++i) {
        uint32_t displacement = displacements[i];
        uint32_t target = displacement + 4 + (int32_t)word_at(image + displacement);
        if (i == 0)
            observed = target;
        check(target == observed && target < 0x0d000000 && !(target % 4), "shared capacity target");
        check(float_at(image + target) == expected, "native capacity reference");
    }
    for (size_t i = 0; i < ARRAY_SIZE(trailer_configuration); ++i)
        check(float_at(image + trailer_configuration[i]) == expected, "native trailer configuration");
}

static void check_pump_search(unsigned char *image, float capacity) {
    unsigned char world[0x2a00] = {0};
    unsigned char trailers[2 * TRAILER_SIZE] = {0};
    const float pumps[4] = {0};
    size_t output[3] = {0};
    store_pointer(world + 0x29f0, trailers);
    store_size(world + 0x29f8, 2);
    world[0x100c] = 1;
    trailers[KIND_OFFSET] = FUEL_TRAILER;
    trailers[TRAILER_SIZE + KIND_OFFSET] = FUEL_TRAILER;
    store_float(trailers + TRAILER_SIZE + 0x188, 2.0f);

    /* Native helper's only dynamic dependency is its imported hypotf. */
    __typeof__(&native_hypot) hypot_callback = native_hypot;
    memcpy(image + 0x97e24a0, &hypot_callback, sizeof hypot_callback);
    pump_search_fn find_pump_target = (pump_search_fn)(image + 0x4d45360);

    store_float(trailers + FUEL_OFFSET, 0.0f);
    find_pump_target(output, world, pumps, 1);
    check(output[0] == 1 && output[1] == 0 && output[2] == 0, "pump selects nearest empty trailer");

    store_float(trailers + FUEL_OFFSET, 4000.0f);
    find_pump_target(output, world, pumps, 1);
    check(output[0] == 1 && output[1] == 0 && output[2] == (size_t)(capacity == 4000.0f),
          "pump considers an older 4,000 L trailer refillable in the mod");

    store_float(trailers + FUEL_OFFSET, capacity);
    find_pump_target(output, world, pumps, 1);
    check(output[0] == 1 && output[1] == 0 && output[2] == 1,
          "pump prefers a refillable trailer beside a full trailer");
}

static void check_paid_pump_quote(unsigned char *image, float capacity) {
    unsigned char world[0x2a00] = {0};
    unsigned char ledger[0x1a00] = {0};
    unsigned char trailer[TRAILER_SIZE] = {0};
    const float pumps[4] = {0};
    unsigned char quote[0x40] = {0};
    store_pointer(world + 0x29f0, trailer);
    store_size(world + 0x29f8, 1);
    store_size(ledger + 0xca8, 100000);
    world[0x100c] = 1;
    trailer[KIND_OFFSET] = FUEL_TRAILER;
    __typeof__(&native_ceil) ceil_callback = native_ceil;
    memcpy(image + 0x97e2408, &ceil_callback, sizeof ceil_callback);
    pump_quote_fn quote_pump = (pump_quote_fn)(image + 0x4d44c60);

    quote_pump(quote, world, pumps, 1, ledger);
    check(quote[0x29] == 0 && float_at(quote + 0x18) == capacity &&
          float_at(quote + 0x20) == capacity, "normal pump quotes the full tank");

    store_float(trailer + FUEL_OFFSET, 3500.0f);
    quote_pump(quote, world, pumps, 1, ledger);
    check(quote[0x29] == 0 && float_at(quote + 0x1c) == 3500.0f &&
          float_at(quote + 0x20) == capacity - 3500.0f, "normal pump quotes remaining litres");

    store_float(trailer + FUEL_OFFSET, capacity - 0.25f);
    quote_pump(quote, world, pumps, 1, ledger);
    if (capacity == 25000.0f) {
        check(quote[0x29] == 0 && float_at(quote + 0x20) == 0.25f,
              "normal pump can quote the final fraction of a litre");
        native_paid_fill(image + 0x7501d82, trailer, float_at(quote + 0x20));
        check(float_at(trailer + FUEL_OFFSET) == capacity,
              "normal pump's quoted final transfer reaches exactly 25,000 L");
    } else {
        check(quote[0x29] == 6, "stock trailer stops at its native tolerance");
    }
    store_float(trailer + FUEL_OFFSET, capacity);
    quote_pump(quote, world, pumps, 1, ledger);
    check(quote[0x29] == 6, "normal pump refuses an already full trailer");

    trailer[KIND_OFFSET] = GENERATOR_TRAILER;
    store_float(trailer + FUEL_OFFSET, 119.99f);
    quote_pump(quote, world, pumps, 1, ledger);
    check(quote[0x29] == 6, "generator retains normal pump tolerance");
}

static void check_saved_litres(unsigned char *image, float capacity) {
    /* The trailer state's fuel_litres field dispatches to this native
       MessagePack number visitor after consuming its float32 marker. */
    saved_float_fn read_saved_float = (saved_float_fn)(image + 0x80161b0);
    const float fixtures[] = {0.0f, 3199.75f, 4000.0f, capacity};
    for (size_t i = 0; i < ARRAY_SIZE(fixtures); ++i) {
        uint32_t native_bits = word_at(&fixtures[i]);
        unsigned char field[] = {
            native_bits >> 24, native_bits >> 16, native_bits >> 8, native_bits,
        };
        unsigned char reader[0x28] = {0};
        unsigned char output[0x20] = {0};
        store_pointer(reader + 0x10, field);
        store_size(reader + 0x18, sizeof field);
        read_saved_float(output, reader, 0xca, 0xca);
        check(output[0] == 9 && float_at(output + 4) == fixtures[i],
              "native saved fuel float decodes exactly");
        check(word_at(reader + 0x18) == 0, "native saved fuel reader consumes the field");
    }
    unsigned char trailer[TRAILER_SIZE] = {0};
    void *sanitize = image + 0x7887213;
    const void *mask = image + 0x9806d40;
    const void *finite = image + 0x99c6620;
    stop_at(image, 0x7887263, "\x83\xf8\x03", 3, "\xc3", 1);
    trailer[KIND_OFFSET] = FUEL_TRAILER;
    store_float(trailer + FUEL_OFFSET, 3199.75f);
    native_save_clamp(sanitize, trailer, mask, finite);
    check(float_at(trailer + FUEL_OFFSET) == 3199.75f, "existing saved fuel survives restoration");
    store_float(trailer + FUEL_OFFSET, 25000.0f);
    native_save_clamp(sanitize, trailer, mask, finite);
    check(float_at(trailer + FUEL_OFFSET) == capacity, "save restoration uses the installed capacity");
    store_float(trailer + FUEL_OFFSET, 30000.0f);
    native_save_clamp(sanitize, trailer, mask, finite);
    check(float_at(trailer + FUEL_OFFSET) == capacity, "save restoration clamps excess fuel");
    trailer[KIND_OFFSET] = GENERATOR_TRAILER;
    native_save_clamp(sanitize, trailer, mask, finite);
    check(float_at(trailer + FUEL_OFFSET) == 120.0f, "saved generator fuel retains its own limit");
}

static void check_native_operations(unsigned char *image, float capacity) {
    unsigned char tanker[TRAILER_SIZE] = {0};
    unsigned char generator[TRAILER_SIZE] = {0};
    unsigned char other_tanker[TRAILER_SIZE] = {0};
    tanker[KIND_OFFSET] = FUEL_TRAILER;
    other_tanker[KIND_OFFSET] = FUEL_TRAILER;
    generator[KIND_OFFSET] = GENERATOR_TRAILER;

    stop_at(image, 0x75028be, "\x80\xfb\x01", 3, "\xc3", 1);
    stop_at(image, 0x7502f91, "\x80\xfb\x01", 3, "\xc3", 1);
    stop_at(image, 0x7504071, "\x80\xfb\x01", 3, "\xc3", 1);
    stop_at(image, 0x750321d, "\x48", 1, "\xc3", 1);
    stop_at(image, 0x4b43870, "\x0f\x2e\x05\xe1\x3d\x2b\x05", 7,
            "\xc3", 1);
    void *paid_entry = image + 0x7501d82;
    void *transfer_entry = image + 0x7501d3f;
    void *hud_entry = image + 0x4b430e1;

    store_float(tanker + FUEL_OFFSET, 4000.0f);
    float fraction = native_hud_fraction(hud_entry, tanker);
    check(fabsf(fraction - 4000.0f / capacity) < 0.00001f, "older save fuel fraction");

    native_paid_fill(paid_entry, tanker, 30000.0f);
    check(float_at(tanker + FUEL_OFFSET) == capacity, "fill to exact maximum");
    native_paid_fill(paid_entry, tanker, 1.0f);
    check(float_at(tanker + FUEL_OFFSET) == capacity, "paid fill cannot overfill");

    native_paid_fill(image + 0x7502874, generator, 200.0f);
    check(float_at(generator + FUEL_OFFSET) == 120.0f, "generator still has 120 L capacity");

    native_transfer(transfer_entry, other_tanker, tanker, 1000.0f);
    check(float_at(other_tanker + FUEL_OFFSET) == 1000.0f &&
          float_at(tanker + FUEL_OFFSET) == capacity - 1000.0f,
          "native transfer moves the requested litres and conserves fuel");

    store_float(other_tanker + FUEL_OFFSET, capacity - 5.0f);
    native_transfer(transfer_entry, other_tanker, tanker, 1000.0f);
    check(float_at(other_tanker + FUEL_OFFSET) == capacity &&
          float_at(tanker + FUEL_OFFSET) == capacity - 1005.0f,
          "native transfer clamps to the recipient's remaining capacity");
    native_transfer(transfer_entry, other_tanker, tanker, 1000.0f);
    check(float_at(other_tanker + FUEL_OFFSET) == capacity &&
          float_at(tanker + FUEL_OFFSET) == capacity - 1005.0f,
          "native transfer to a full recipient moves zero litres");

    store_float(tanker + FUEL_OFFSET, 0.0f);
    store_float(other_tanker + FUEL_OFFSET, 15.0f);
    native_transfer(transfer_entry, tanker, other_tanker, 100.0f);
    check(float_at(tanker + FUEL_OFFSET) == 15.0f &&
          float_at(other_tanker + FUEL_OFFSET) == 0.0f, "native transfer cannot exceed source fuel");

    unsigned char machine[0x620] = {0};
    uint32_t machine_capacity_table = 0xb3339b0;
    float machine_capacity = float_at(image + machine_capacity_table);
    check(machine_capacity > 0 && machine_capacity < capacity, "known machine capacity table");
    store_float(tanker + FUEL_OFFSET, capacity);
    store_float(machine + 0x590, 0.5f);
    native_machine_transfer(image + 0x7501c75, machine, tanker, machine_capacity);
    check(float_at(machine + 0x590) == 1.0f &&
          float_at(tanker + FUEL_OFFSET) == capacity - machine_capacity / 2.0f,
          "a machine refuels from the trailer at its own capacity");
    native_machine_transfer(image + 0x7501c75, machine, tanker, machine_capacity);
    check(float_at(machine + 0x590) == 1.0f &&
          float_at(tanker + FUEL_OFFSET) == capacity - machine_capacity / 2.0f,
          "a full machine consumes no trailer fuel");
}

int main(int argc, char **argv) {
    if (argc != 2 && (argc != 3 || strcmp(argv[2], "--stock"))) {
        fprintf(stderr, "Usage: %s game.exe [--stock]\n", argv[0]);
        return EXIT_FAILURE;
    }
    check(sizeof(size_t) == 8, "run the native fixture on x86-64");
    float capacity = argc == 3 ? 4000.0f : 25000.0f;
    unsigned char *image = map_image(argv[1]);
    check_capacity_sites(image, capacity);
    check_saved_litres(image, capacity);
    check_pump_search(image, capacity);
    check_native_operations(image, capacity);
    check_paid_pump_quote(image, capacity);
    printf("%.0f L: capacity configuration, save restore, pump choice and quote, HUD fraction, paid fill, trailer and machine transfer, and generator capacity passed.\n",
           capacity);
    return EXIT_SUCCESS;
}
