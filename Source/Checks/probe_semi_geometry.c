#define _GNU_SOURCE
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

struct RustVec {
    size_t capacity;
    unsigned char *parts;
    size_t length;
};

typedef void (__attribute__((ms_abi)) *trailer_collision_shapes)(struct RustVec *, unsigned char *);
typedef void (__attribute__((ms_abi)) *trailer_wheel_point)(float *, const void **, size_t);

static void verify(int condition, const char *message) {
    if (!condition) {
        fprintf(stderr, "FAIL: %s\n", message);
        exit(EXIT_FAILURE);
    }
}

static float float_at(const unsigned char *bytes) {
    float value;
    memcpy(&value, bytes, sizeof value);
    return value;
}

static void * __attribute__((ms_abi)) allocate_parts(void *context, unsigned flags, size_t count) {
    (void) context;
    (void) flags;
    return calloc(1, count);
}

static void private_jump(unsigned char *patch, void *target) {
    unsigned char jump[] = {0x48, 0xb8, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xe0};
    memcpy(jump + 2, &target, sizeof target);
    memcpy(patch, jump, sizeof jump);
}

static int close_to(float x, float y) {
    return fabsf(x - y) < 0.00002f;
}

static void check_colliders(const unsigned char *image, float angle, size_t axis) {
    const float chassis_quaternion[4] = {
        axis == 0 ? sinf(angle / 2) : 0.0f,
        axis == 1 ? sinf(angle / 2) : 0.0f,
        axis == 2 ? sinf(angle / 2) : 0.0f,
        cosf(angle / 2)
    };
    const float translation[3] = {5.0f, 2.0f, 12.0f};
    unsigned char state[0x238] = {0};
    memcpy(state + 0x178, chassis_quaternion, sizeof chassis_quaternion);
    memcpy(state + 0x188, translation, sizeof translation);
    state[0x230] = 2;

    static const float center[2][3] = {{0.0f, 2.66f, -0.1f}, {0.0f, 1.4f, -0.1f}};
    static const float half_size[2][3] = {{1.2f, 0.94f, 4.55f}, {1.22f, 0.18f, 5.5f}};
    struct RustVec output;
    ((trailer_collision_shapes) (image + 0x789e8a0))(&output, state);
    verify(output.length == 2, "native tank and frame collision boxes");
    for (size_t part = 0; part < output.length; ++part) {
        const unsigned char *box = output.parts + part * 60;
        float expected[3];
        memcpy(expected, center[part], sizeof expected);
        size_t left = (axis + 1) % 3;
        size_t right = (axis + 2) % 3;
        expected[left] = cosf(angle) * center[part][left] - sinf(angle) * center[part][right];
        expected[right] = sinf(angle) * center[part][left] + cosf(angle) * center[part][right];
        for (size_t coordinate = 0; coordinate < 3; ++coordinate) {
            verify(close_to(float_at(box + 0x10 + coordinate * 4), expected[coordinate] + translation[coordinate]),
                   "native collision center follows local-to-world rotation and translation");
            verify(close_to(float_at(box + 0x2c + coordinate * 4), half_size[part][coordinate]),
                   "native collision half size matches tanker geometry");
        }
        verify(memcmp(box + 0x1c, chassis_quaternion, sizeof chassis_quaternion) == 0,
               "native collision orientation follows trailer body");
    }
    free(output.parts);
}

static void check_six_wheel_config(const unsigned char *image) {
    static const float expected_z[3] = {-2.45f, -3.68f, -4.91f};
    const unsigned char *simulation = image + 0xb1f36ac;
    const unsigned char *presentation = image + 0x9f78a80;
    verify(close_to(float_at(image + 0xa1b0c7c), 1.0f), "native fuel model scale is 1:1");
    verify(memcmp(simulation, presentation, 0x94) == 0, "simulation and presentation geometry agree");
    verify(close_to(float_at(simulation + 0x30), 0.0f) &&
           close_to(float_at(simulation + 0x34), 1.20f) &&
           close_to(float_at(simulation + 0x38), 4.04f), "native fifth-wheel local center");
    verify(close_to(float_at(simulation + 0x6c), -1.05f) &&
           close_to(float_at(simulation + 0x70), 1.05f) &&
           close_to(float_at(simulation + 0x74), 0.563f), "native wheel track and radius");
    for (size_t axle = 0; axle < 3; ++axle) {
        verify(close_to(float_at(simulation + 0x60 + axle * 4), expected_z[axle]),
               "native axle centers match asset");
    }

    // The fuel trailer's four-way native wheel switch points to the proven
    // platform six-wheel renderer. Other trailer types retain their entries.
    int32_t targets[4];
    memcpy(targets, image + 0xa1c89ac, sizeof targets);
    verify(targets[0] + 0xa1c89ac == 0x3f66d39 &&
           targets[1] + 0xa1c89ac == 0x3f671f7 &&
           targets[2] + 0xa1c89ac == 0x3f671f7 &&
           targets[3] + 0xa1c89ac == 0x3f67194, "native six-wheel dispatch is scoped to fuel trailer");
}

static void check_neutral_wheel_pose(const unsigned char *image) {
    _Alignas(16) const float quaternion[4] = {0, 0, 0, 1};
    _Alignas(16) const float transform[10] = {0, 0, 0, 1, 0, 0, 0, 1, 1, 1};
    const void *terrain = NULL;
    unsigned char state[0x238] = {0};
    state[0x230] = 2;
    const void *parameters[] = {state, transform, transform, &terrain, NULL, quaternion};
    trailer_wheel_point pose = (trailer_wheel_point) (image + 0x44625c0);
    for (size_t wheel = 0; wheel < 6; ++wheel) {
        float correction[3];
        pose(correction, parameters, wheel);
        verify(close_to(correction[0], 0.0f) && close_to(correction[1], 0.0f) &&
               close_to(correction[2], 0.0f), "all six native wheel poses retain their authored centers at rest");
    }
}

int main(int argc, char **argv) {
    verify(argc == 2, "provide a supported patched Groundwork 0.1.4.8 executable");
    int descriptor = open(argv[1], O_RDONLY);
    verify(descriptor >= 0, "open game fixture");
    const size_t image_size = 0xc8ac000;
    unsigned char *image = mmap((void *) 0x140000000ull, image_size,
        PROT_READ | PROT_WRITE | PROT_EXEC, MAP_ANONYMOUS | MAP_PRIVATE | MAP_FIXED_NOREPLACE, -1, 0);
    verify(image != MAP_FAILED, "map privately at native preferred base");
    verify(pread(descriptor, image + 0x1000, 0x97f7d5b, 0x400) == 0x97f7d5b, "read native text");
    verify(pread(descriptor, image + 0x97f9000, 0x30b288a, 0x97f8200) == 0x30b288a, "read native data");
    close(descriptor);
    private_jump(image + 0x8ede6b0, allocate_parts);
    check_six_wheel_config(image);
    check_neutral_wheel_pose(image);
    check_colliders(image, 0.0f, 1);
    check_colliders(image, 0.38f, 0);
    check_colliders(image, 0.88f, 1);
    check_colliders(image, -0.47f, 2);
    munmap(image, image_size);
    puts("Native fifth-wheel geometry, all six wheel slots, and rotating tanker collision boxes verified.");
    return EXIT_SUCCESS;
}
