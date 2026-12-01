#include <stdint.h>
#include "trailer_identity.h"

typedef struct { float x, y, z; } Point;
typedef struct { Point vector; float w; } Rotation;

typedef struct {
    uint32_t kind, flags, reserved[2];
    Point center;
    Rotation rotation;
    Point half_size;
    uint32_t tail;
} NativeBox;

typedef struct {
    size_t capacity;
    NativeBox *parts;
    size_t length;
} NativeParts;

_Static_assert(sizeof(NativeBox) == 60, "native oriented box size");
_Static_assert(offsetof(NativeBox, center) == 0x10, "native center ABI");
_Static_assert(offsetof(NativeBox, rotation) == 0x1c, "native rotation ABI");
_Static_assert(offsetof(NativeBox, half_size) == 0x2c, "native extents ABI");

extern RSG_WIN RSG_PRIVATE void *rsg_native_alloc(void *, unsigned, size_t);
extern RSG_WIN RSG_PRIVATE void rsg_native_oom(size_t, size_t) __attribute__((noreturn));

static Point add(Point a, Point b)
{
    return (Point){a.x + b.x, a.y + b.y, a.z + b.z};
}

static Point scale(Point p, float n)
{
    return (Point){p.x * n, p.y * n, p.z * n};
}

static Point cross(Point a, Point b)
{
    return (Point){a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
}

static Point transform(Point point, Rotation rotation, Point translation)
{
    Point twice = scale(cross(rotation.vector, point), 2.0f);
    return add(add(add(point, scale(twice, rotation.w)), cross(rotation.vector, twice)), translation);
}

static int is_finite(Point p)
{
    return __builtin_isfinite(p.x) && __builtin_isfinite(p.y) && __builtin_isfinite(p.z);
}

RSG_WIN RSG_PRIVATE NativeParts *rsg_tanker_collision_parts(NativeParts *result, const unsigned char *state)
{
    Rotation rotation;
    Point translation;
    __builtin_memcpy(&rotation, state + 0x178, sizeof rotation);
    __builtin_memcpy(&translation, state + 0x188, sizeof translation);
    if (!is_finite(translation) || !is_finite(rotation.vector) || !__builtin_isfinite(rotation.w)) {
        *result = (NativeParts){0, (NativeBox *)(uintptr_t)4, 0};
        return result;
    }

    /* Keep the rear frame low and leave clearance under the kingpin approach. */
    static const Point centers[] = {
        {0.0f, 2.66f, -1.589f},
        {0.0f, 1.40f, -3.7315f},
        {0.0f, 1.66f, 3.1185f},
    };
    static const Point extents[] = {
        {1.20f, 0.94f, 6.109f},
        {1.22f, 0.18f, 4.9315f},
        {1.22f, 0.06f, 1.9185f},
    };
    const size_t count = sizeof(centers) / sizeof(centers[0]);
    NativeBox *parts = rsg_native_alloc(NULL, 0, count * sizeof(*parts));
    if (!parts)
        rsg_native_oom(_Alignof(NativeBox), count * sizeof(*parts));
    for (size_t i = 0; i < count; ++i) {
        parts[i] = (NativeBox){
            .kind = 1,
            .center = transform(centers[i], rotation, translation),
            .rotation = rotation,
            .half_size = extents[i],
        };
    }
    *result = (NativeParts){count, parts, count};
    return result;
}
