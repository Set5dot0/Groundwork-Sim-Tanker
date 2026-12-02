#include <float.h>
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

static Rotation compose(Rotation body, Rotation local)
{
    Point axis = add(add(scale(body.vector, local.w), scale(local.vector, body.w)),
                     cross(body.vector, local.vector));
    float dot = body.vector.x * local.vector.x + body.vector.y * local.vector.y
              + body.vector.z * local.vector.z;
    return (Rotation){axis, body.w * local.w - dot};
}

typedef struct {
    Point center;
    Point half_size;
    Rotation orientation;
} TankerPart;

#define BOX(x, y, z, hx, hy, hz) {{x, y, z}, {hx, hy, hz}, {{0, 0, 0}, 1}}
#define RAIL_PAIR(x, y, z, half_length, qx, qz, qw) \
    {{x, y, z}, {0.036f, half_length, 0.036f}, {{qx, 0, qz}, qw}}, \
    {{(x) + 0.30f, y, z}, {0.036f, half_length, 0.036f}, {{qx, 0, qz}, qw}}
#define RUNG(x, y, z) BOX(x, y, z, 0.153f, 0.024f, 0.024f)

#define TANK_RIB(z, depth, along, across, qz, qw) \
    {{0, 2.66f, z}, {along, across, depth}, {{0, 0, qz}, qw}}
#define END_HEAD(z, depth, scale) \
    BOX(0, 2.66f, z, (scale)*1.1405f, (scale)*0.4882f, depth), \
    BOX(0, 2.66f, z, (scale)*0.4025f, (scale)*0.9233f, depth), \
    TANK_RIB(z, depth, (scale)*1.0147f, (scale)*0.3188f,  0.38268343f, 0.92387953f), \
    TANK_RIB(z, depth, (scale)*1.0147f, (scale)*0.3188f, -0.38268343f, 0.92387953f)
#define PAIR(x, y, z, hx, hy, hz) BOX(-(x), y, z, hx, hy, hz), BOX((x), y, z, hx, hy, hz)
#define TYRE(x, z) \
    BOX(x, 0.563f, z, 0.290f, 0.510f, 0.275f), \
    BOX(x, 0.563f, z, 0.290f, 0.275f, 0.510f), \
    {{x, 0.563f, z}, {0.290f, 0.510f, 0.260f}, {{ 0.38268343f, 0, 0}, 0.92387953f}}, \
    {{x, 0.563f, z}, {0.290f, 0.510f, 0.260f}, {{-0.38268343f, 0, 0}, 0.92387953f}}
#define AXLE(z) TYRE(-0.939f, z), TYRE(0.939f, z), BOX(0, 0.563f, z, 0.990f, 0.076f, 0.076f)

/* The longitudinal prisms approximate the elliptical barrel without the
   empty corners of a rectangular hull. Each head narrows to the mesh tip. */
static const TankerPart shell[] = {
    BOX(0, 2.660f, -1.589f, 1.1716f, 0.3936f, 5.570f),
    BOX(0, 2.660f, -1.589f, 0.1967f, 0.9366f, 5.570f),
    TANK_RIB(-1.589f, 5.570f, 1.1009f, 0.2298f,  0.25881905f, 0.96592583f),
    TANK_RIB(-1.589f, 5.570f, 1.1009f, 0.2298f, -0.25881905f, 0.96592583f),
    TANK_RIB(-1.589f, 5.570f, 0.9639f, 0.2890f,  0.50000000f, 0.86602540f),
    TANK_RIB(-1.589f, 5.570f, 0.9639f, 0.2890f, -0.50000000f, 0.86602540f),
    END_HEAD(-7.253f, 0.096f, 0.934f),
    END_HEAD(-7.428f, 0.081f, 0.799f),
    END_HEAD(-7.563f, 0.056f, 0.603f),
    END_HEAD(-7.648f, 0.031f, 0.354f),
    BOX(0, 2.66f, -7.688f, 0.154f, 0.118f, 0.011f),
    END_HEAD(4.075f, 0.096f, 0.934f),
    END_HEAD(4.250f, 0.081f, 0.799f),
    END_HEAD(4.385f, 0.056f, 0.603f),
    END_HEAD(4.470f, 0.031f, 0.354f),
    BOX(0, 2.66f, 4.510f, 0.154f, 0.118f, 0.011f),
};

static const TankerPart layout[] = {
    /* Longitudinal rails, raised rub rails, head beam, crossmembers and
       upper kingpin plate. Keep the underside of the coupling unobstructed. */
    PAIR(0.540f, 1.380f, -3.205f, 0.108f, 0.166f, 5.163f),
    PAIR(1.180f, 1.550f, -3.080f, 0.047f, 0.062f, 5.059f),
    BOX(0, 1.360f, -7.758f, 1.117f, 0.087f, 0.067f),
    BOX(0, 1.360f, -6.268f, 1.117f, 0.087f, 0.067f),
    BOX(0, 1.360f, -3.879f, 1.117f, 0.087f, 0.067f),
    BOX(0, 1.360f, -2.037f, 1.117f, 0.087f, 0.067f),
    BOX(0, 1.360f,  0.292f, 1.117f, 0.087f, 0.067f),

    /* Protective side bars and posts, then the two fuel/tool cabinets.
       These are below the original body box and meet ground walking. */
    PAIR(1.195f, 0.620f, -1.067f, 0.057f, 0.040f, 2.945f),
    PAIR(1.195f, 0.821f, -1.067f, 0.065f, 0.040f, 2.945f),
    PAIR(1.195f, 0.970f, -4.005f, 0.061f, 0.372f, 0.047f),
    PAIR(1.195f, 0.970f, -1.930f, 0.061f, 0.372f, 0.047f),
    PAIR(1.195f, 0.970f,  1.880f, 0.061f, 0.372f, 0.047f),
    BOX(-1.043f, 1.225f, 0.090f, 0.207f, 0.294f, 1.055f),
    BOX( 1.070f, 1.225f, 0.090f, 0.231f, 0.294f, 1.055f),
    BOX(-1.291f, 1.250f, -0.430f, 0.052f, 0.081f, 0.081f),
    BOX(-1.291f, 1.250f,  0.650f, 0.052f, 0.081f, 0.081f),

    /* Tandem-side fenders and all three independently located axle pairs. */
    PAIR(1.025f, 1.245f, -6.668f, 0.285f, 0.091f, 1.763f),
    AXLE(-5.428f), AXLE(-6.658f), AXLE(-7.888f),

    /* Landing-gear sleeves and braces, placed aft with the model. */
    PAIR(0.630f, 1.020f, 1.500f, 0.078f, 0.351f, 0.081f),
    {{-0.630f, 1.140f, 1.165f}, {0.058f, 0.410f, 0.059f}, {{-0.4012f, 0, 0}, 0.9160f}},
    {{ 0.630f, 1.140f, 1.165f}, {0.058f, 0.410f, 0.059f}, {{-0.4012f, 0, 0}, 0.9160f}},
    BOX(-0.812f, 1.220f, 1.601f, 0.225f, 0.117f, 0.118f),

    /* Rear underride guard, angled support posts, and three light pods. */
    BOX(0.0f, 0.520f, -8.582f, 1.278f, 0.097f, 0.084f),
    {{-0.69f, 0.975f, -8.428f}, {0.072f, 0.402f, 0.072f}, {{0.177706f, 0, 0}, 0.984083f}},
    {{ 0.69f, 0.975f, -8.428f}, {0.072f, 0.402f, 0.072f}, {{0.177706f, 0, 0}, 0.984083f}},
    BOX(-0.877f, 1.173f, -8.398f, 0.375f, 0.121f, 0.131f),
    BOX( 0.877f, 1.173f, -8.398f, 0.375f, 0.121f, 0.131f),
    BOX(0.0f, 1.040f, -8.416f, 0.761f, 0.056f, 0.047f),
    BOX(0.0f, 1.044f, -8.428f, 0.223f, 0.048f, 0.083f),

    /* Fit each rear ladder rail and rung, leaving open space beside and
       between them. Rail orientations follow the GLB centerline. */
    BOX(0.70f, 2.185f, -8.438f, 0.032f, 0.897f, 0.032f),
    BOX(1.00f, 2.185f, -8.438f, 0.032f, 0.897f, 0.032f),
    RAIL_PAIR(0.605f, 3.255f, -8.363f, 0.239f, 0.184625f, 0.233858f, 0.954581f),
    RAIL_PAIR(0.440f, 3.580f, -8.188f, 0.219f, 0.274393f, 0.192075f, 0.942240f),
    RAIL_PAIR(0.370f, 3.690f, -7.153f, 0.947f, 0.722060f, 0, 0.691830f),
    RUNG(0.85f, 1.490f, -8.438f),
    RUNG(0.85f, 1.758f, -8.438f),
    RUNG(0.85f, 2.026f, -8.438f),
    RUNG(0.85f, 2.294f, -8.438f),
    RUNG(0.85f, 2.562f, -8.438f),
    RUNG(0.85f, 2.830f, -8.438f),
    RUNG(0.75f, 3.098f, -8.438f),
    RUNG(0.65f, 3.366f, -8.368f),
};

/* Exposed nose pieces stay above the fifth-wheel approach. The native
   pedestrian sweep can test these against the player's upper body. */
static const TankerPart nose[] = {
    PAIR(1.180f, 1.606f, 3.300f, 0.047f, 0.006f, 1.322f),
    BOX(0, 1.616f, 4.960f, 0.972f, 0.016f, 0.067f),
    PAIR(0.315f, 1.668f, 4.563f, 0.028f, 0.068f, 0.028f),
    BOX(0, 1.684f, 4.568f, 0.355f, 0.084f, 0.034f),

};
#define WALK_PART UINT32_C(0x47575253)
#define WALK_NOSE UINT32_C(0x5253474e)
#define WALK_NOSE_BEAM UINT32_C(0x52534742)

static const TankerPart catwalk = BOX(0.470f, 3.630f, -6.230f, 0.294f, 0.018f, 0.200f);

static const TankerPart sliding_gear[] = {
    PAIR(0.630f, 0.442f, 1.500f, 0.058f, 0.367f, 0.062f),
    PAIR(0.630f, 0.045f, 1.500f, 0.181f, 0.045f, 0.156f),
};

#define COUNT(array) (sizeof(array) / sizeof((array)[0]))
#undef AXLE
#undef TYRE
#undef PAIR
#undef END_HEAD
#undef TANK_RIB
#undef RUNG
#undef RAIL_PAIR
#undef BOX

static int is_finite(Point p)
{
    return __builtin_isfinite(p.x) && __builtin_isfinite(p.y) && __builtin_isfinite(p.z);
}

static NativeBox world_box(TankerPart part, Rotation rotation, Point translation)
{
    return (NativeBox){
        .kind = 1,
        .reserved = {WALK_PART},
        .center = transform(part.center, rotation, translation),
        .rotation = compose(rotation, part.orientation),
        .half_size = part.half_size,
    };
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

    const size_t static_count = COUNT(shell) + COUNT(layout);
    const size_t physical_nose_count = COUNT(nose);
    const size_t count = static_count + physical_nose_count + 1 + COUNT(sliding_gear);
    NativeBox *parts = rsg_native_alloc(NULL, 0, count * sizeof(*parts));
    if (!parts)
        rsg_native_oom(_Alignof(NativeBox), count * sizeof(*parts));
    for (size_t i = 0; i < COUNT(shell); ++i)
        parts[i] = world_box(shell[i], rotation, translation);
    for (size_t i = 0; i < COUNT(layout); ++i)
        parts[COUNT(shell) + i] = world_box(layout[i], rotation, translation);
    for (size_t i = 0; i < physical_nose_count; ++i) {
        parts[static_count + i] = world_box(nose[i], rotation, translation);
        parts[static_count + i].reserved[0] = i == 2 ? WALK_NOSE_BEAM : WALK_NOSE;
    }
    parts[static_count + physical_nose_count] = world_box(catwalk, rotation, translation);
    const float landing_lift = state[0x232] == 2 ? 0.42f : 0.0f;
    for (size_t i = 0; i < COUNT(sliding_gear); ++i) {
        TankerPart part = sliding_gear[i];
        part.center.y += landing_lift;
        parts[static_count + physical_nose_count + 1 + i] = world_box(part, rotation, translation);
    }
    *result = (NativeParts){count, parts, count};
    return result;
}


static Rotation inverse(Rotation q)
{
    return (Rotation){scale(q.vector, -1.0f), q.w};
}

/* Intersect a vertical world ray with the same oriented parts as the hull.
   A surface can support a nearby or descending player, never one below it. */
static float surface_on_part(TankerPart part, Point start, Point up, float highest)
{
    const Rotation orientation = inverse(part.orientation);
    const Point origin = transform(start, orientation,
        transform(scale(part.center, -1.0f), orientation, (Point){0, 0, 0}));
    const Point ray = transform(up, orientation, (Point){0, 0, 0});
    const float starts[] = {origin.x, origin.y, origin.z};
    const float directions[] = {ray.x, ray.y, ray.z};
    const float halves[] = {part.half_size.x, part.half_size.y, part.half_size.z};
    float enter = -FLT_MAX;
    float exit = FLT_MAX;
    for (size_t axis = 0; axis < 3; ++axis) {
        const float pos = starts[axis];
        const float vel = directions[axis];
        const float half = halves[axis];
        if (__builtin_fabsf(vel) < 0.00001f) {
            if (__builtin_fabsf(pos) > half)
                return -FLT_MAX;
            continue;
        }
        const float sign_half = vel > 0 ? half : -half;
        const float first = (-sign_half - pos) / vel;
        const float last = (sign_half - pos) / vel;
        if (first > enter)
            enter = first;
        if (last < exit)
            exit = last;
    }
    return exit >= enter && exit <= highest ? exit : -FLT_MAX;
}

RSG_WIN RSG_PRIVATE uint64_t rsg_tanker_find_surface(const unsigned char *state, float x, float z, float feet)
{
    Rotation rotation;
    Point translation;
    __builtin_memcpy(&rotation, state + 0x178, sizeof rotation);
    __builtin_memcpy(&translation, state + 0x188, sizeof translation);
    const Point start = {x - translation.x, 0, z - translation.z};
    const float highest = feet + 0.48f - translation.y;
    if (!is_finite(start) || !is_finite(rotation.vector) || !__builtin_isfinite(rotation.w)
        || !__builtin_isfinite(highest) || start.x*start.x + start.z*start.z > 90.0f)
        return 0;

    const Rotation orientation = inverse(rotation);
    const Point local_start = transform(start, orientation, (Point){0, 0, 0});
    const Point local_up = transform((Point){0, 1, 0}, orientation, (Point){0, 0, 0});
    float surface = surface_on_part(catwalk, local_start, local_up, highest);
    for (size_t i = 0; i < COUNT(shell); ++i) {
        const float height = surface_on_part(shell[i], local_start, local_up, highest);
        if (height > surface)
            surface = height;
    }
    if (surface == -FLT_MAX)
        return 0;
    surface += translation.y;
    uint32_t bits;
    __builtin_memcpy(&bits, &surface, sizeof bits);
    return ((uint64_t)bits << 32) | 1;
}
