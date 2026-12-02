/* Continuous on-foot contact for the thin, oriented custom trailer parts. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define WIN __attribute__((ms_abi))
#define HIDDEN __attribute__((visibility("hidden")))

enum {
    TANKER_PART = UINT32_C(0x47575253),
    DUMP_PART = UINT32_C(0x47574454),
    TANKER_NOSE = UINT32_C(0x5253474e),
    TANKER_NOSE_BEAM = UINT32_C(0x52534742),
};

typedef struct { float x, y, z; } Point;
typedef struct { Point imaginary; float w; } Rotation;
typedef struct {
    uint32_t kind, flags, reserved[2];
    Point center;
    Rotation rotation;
    Point half_size;
    uint32_t tail;
} NativeBox;

_Static_assert(sizeof(NativeBox) == 60 && offsetof(NativeBox, half_size) == 0x2c,
               "native oriented box ABI");

extern WIN HIDDEN bool trailer_native_player_contact(Point *position, Point *velocity,
    const NativeBox *parts, size_t count, float margin, float body_height, float step);

static const float player_radius = 0.10f;
static const float standing_height = 1.66f;

static Point add(Point a, Point b)
{
    return (Point){a.x + b.x, a.y + b.y, a.z + b.z};
}

static Point subtract(Point a, Point b)
{
    return (Point){a.x - b.x, a.y - b.y, a.z - b.z};
}

static Point scale(Point p, float s)
{
    return (Point){p.x * s, p.y * s, p.z * s};
}

static float dot(Point a, Point b)
{
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

static Point cross(Point a, Point b)
{
    return (Point){a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
}

static Point rotate(Point p, Rotation q)
{
    Point twice = scale(cross(q.imaginary, p), 2.0f);
    return add(add(p, scale(twice, q.w)), cross(q.imaginary, twice));
}

static bool point_is_finite(Point p)
{
    return __builtin_isfinite(p.x) && __builtin_isfinite(p.y) && __builtin_isfinite(p.z);
}

static bool tanker_nose(const NativeBox *box)
{
    return box->kind == 1 && (box->reserved[0] == TANKER_NOSE || box->reserved[0] == TANKER_NOSE_BEAM);
}

static bool custom_part(const NativeBox *box)
{
    return box->kind == 1 && (box->reserved[0] == TANKER_PART || box->reserved[0] == DUMP_PART || tanker_nose(box));
}

static NativeBox pedestrian_box(const NativeBox *box)
{
    NativeBox fitted = *box;
    if (fitted.reserved[0] == TANKER_NOSE_BEAM) {
        /* The pedestrian upper-body extension sits above the fifth wheel. */
        fitted.center = add(fitted.center, rotate((Point){0, -0.105f, 0}, fitted.rotation));
        fitted.half_size.y = 0.121f;
    }
    return fitted;
}

typedef struct {
    float enter, exit;
    Point normal;
    bool starts_inside;
} Interval;

static float projected_half_size(Point axis, Point half_size)
{
    return __builtin_fabsf(axis.x)*half_size.x + __builtin_fabsf(axis.y)*half_size.y
         + __builtin_fabsf(axis.z)*half_size.z;
}

/* Clip the time interval on each separating axis. The player AABB stays
   upright while the trailer box follows the chassis or raised dump bed. */
static bool clip_axis(Interval *time, Point axis, Point offset, Point travel,
                      Point player_half_size, const Point axes[3], Point trailer_half_size)
{
    if (dot(axis, axis) < 0.000001f)
        return true;
    const float reach = projected_half_size(axis, player_half_size) +
        projected_half_size((Point){dot(axis, axes[0]), dot(axis, axes[1]), dot(axis, axes[2])},
                            trailer_half_size);
    const float start = dot(offset, axis);
    const float motion = dot(travel, axis);
    if (__builtin_fabsf(start) >= reach - 0.00001f)
        time->starts_inside = false;
    if (__builtin_fabsf(motion) < 0.000001f)
        return __builtin_fabsf(start) < reach - 0.00001f;

    const float side = motion > 0 ? -1.0f : 1.0f;
    const float enter = (side * reach - start) / motion;
    const float exit = (-side * reach - start) / motion;
    if (enter >= time->enter) {
        time->enter = enter;
        time->normal = scale(axis, side);
    }
    if (exit < time->exit)
        time->exit = exit;
    return time->enter < time->exit;
}

static bool hit_box(NativeBox box, Point start, Point travel, Point player_half_size, Interval *time)
{
    const Point world[3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    const Point offset = subtract(start, box.center);
    const float reach = box.half_size.x + box.half_size.y + box.half_size.z;
    if (__builtin_fabsf(offset.x) > reach + player_half_size.x + __builtin_fabsf(travel.x) ||
        __builtin_fabsf(offset.y) > reach + player_half_size.y + __builtin_fabsf(travel.y) ||
        __builtin_fabsf(offset.z) > reach + player_half_size.z + __builtin_fabsf(travel.z))
        return false;

    const Point axes[3] = {rotate(world[0], box.rotation), rotate(world[1], box.rotation),
                           rotate(world[2], box.rotation)};
    *time = (Interval){.enter = -1.0f, .exit = 1.0f, .starts_inside = true};
    for (unsigned i = 0; i < 3; ++i) {
        if (!clip_axis(time, world[i], offset, travel, player_half_size, axes, box.half_size) ||
            !clip_axis(time, axes[i], offset, travel, player_half_size, axes, box.half_size))
            return false;
        for (unsigned j = 0; j < 3; ++j)
            if (!clip_axis(time, cross(world[i], axes[j]), offset, travel, player_half_size, axes, box.half_size))
                return false;
    }
    if (time->starts_inside || time->exit <= 0.0f)
        return false;
    if (time->enter < 0.0f)
        time->enter = 0.0f;

    /* Vertical contact belongs to the native ground and trailer floor solvers. */
    time->normal.y = 0;
    return dot(time->normal, time->normal) > 0.000001f && dot(time->normal, travel) < -0.000001f;
}

static Point slide(Point motion, Point normal, float normal_squared)
{
    const float inward = dot(motion, normal);
    if (inward < 0)
        motion = subtract(motion, scale(normal, inward / normal_squared));
    return motion;
}

static bool sweep_player(Point *position, Point *velocity, const NativeBox *parts, size_t count,
                         float step, const Point *previous)
{
    if (!point_is_finite(*position) || !point_is_finite(*previous))
        return false;
    const float lower_height = step >= 0 && step < standing_height ? step : 0.48f;
    const float center_height = (standing_height + lower_height) * 0.5f;
    const Point half_size = {player_radius, center_height - lower_height, player_radius};
    Point start = *previous;
    start.y += center_height;
    Point travel = subtract(*position, *previous);
    bool collided = false;
    /* Stop at the first hit, then test any movement left along its face. */
    for (unsigned pass = 0; pass < 3; ++pass) {
        if (__builtin_fabsf(travel.x) + __builtin_fabsf(travel.z) < 0.000001f)
            break;
        Interval first = {.enter = 1.0f};
        for (size_t i = 0; i < count; ++i) {
            if (!custom_part(&parts[i]))
                continue;
            Interval hit;
            if (hit_box(pedestrian_box(&parts[i]), start, travel, half_size, &hit) && hit.enter < first.enter)
                first = hit;
        }
        if (first.enter == 1.0f) {
            start = add(start, travel);
            break;
        }

        const float normal_squared = dot(first.normal, first.normal);
        const float approach = -dot(first.normal, travel);
        const float skin = 0.005f * __builtin_sqrtf(normal_squared);
        const float safe_fraction = first.enter > skin / approach ? first.enter - skin / approach : 0.0f;
        start = add(start, scale(travel, safe_fraction));
        travel = slide(scale(travel, 1.0f - safe_fraction), first.normal, normal_squared);
        *velocity = slide(*velocity, first.normal, normal_squared);
        collided = true;
    }
    if (collided) {
        position->x = start.x;
        position->z = start.z;
    }
    return collided;
}

WIN HIDDEN bool trailer_player_collision(Point *position, Point *velocity,
    const NativeBox *parts, size_t count, float margin, float body_height, float step, const Point *previous)
{
    bool contact = trailer_native_player_contact(position, velocity, parts, count, margin, body_height, step);
    for (size_t i = 0; i < count; ++i) {
        if (tanker_nose(&parts[i])) {
            const NativeBox fitted = pedestrian_box(&parts[i]);
            contact |= trailer_native_player_contact(position, velocity, &fitted, 1, margin, standing_height, step);
        }
    }
    return sweep_player(position, velocity, parts, count, step, previous) || contact;
}
