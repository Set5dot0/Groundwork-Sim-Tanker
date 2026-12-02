#include <stddef.h>
#include "../trailer_identity.h"

enum {
    PLAYER_POSITION = 0xff0,
    PLAYER_ON_FOOT = 0x100c,
    TRAILER_POSE = 0x178,
    TRAILER_POSITION = 0x188,
    MACHINE_FUEL_FRACTION = 0x590,
    MACHINE_POSITION = 0x594,
    MACHINE_ELECTRIC = 0x604,
    MACHINE_SIZE = 0x620,
    MACHINES_POINTER = 0x2e48,
    MACHINES_LENGTH = 0x2e50,
};

typedef struct { float x, y, z; } Point;
typedef struct { Point vector; float scalar; } Rotation;
typedef struct { Point fill; Point dispense; Point outward; } ServicePanel;
typedef struct { Point fill; Point dispense; Point right; } ServiceCenters;
typedef struct {
    size_t present;
    size_t tanker_index;
    size_t machine_index;
    float distance;
} MachineFuelChoice;

RSG_WIN RSG_PRIVATE void rsg_native_machine_selector(MachineFuelChoice *result,
                                                    const void *world, size_t tanker_index,
                                                    const void *tanker);

static const float operator_reach = 1.55f;
static const float hose_reach = 5.0f;

static Point read_point(const unsigned char *record, size_t offset)
{
    Point point;
    __builtin_memcpy(&point, record + offset, sizeof point);
    return point;
}

static Point plus(Point a, Point b)
{
    return (Point){a.x + b.x, a.y + b.y, a.z + b.z};
}

static Point minus(Point a, Point b)
{
    return (Point){a.x - b.x, a.y - b.y, a.z - b.z};
}

static Point scale(Point u, float s)
{
    return (Point){u.x*s, u.y*s, u.z*s};
}

static float dot(Point a, Point b)
{
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

static Point cross(Point a, Point b)
{
    return (Point){a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
}

static Point rotate(Point point, Rotation rotation)
{
    const Point twice = scale(cross(rotation.vector, point), 2.0f);
    return plus(plus(point, scale(twice, rotation.scalar)), cross(rotation.vector, twice));
}

/* Extend the modeled valve locations to the opposite side in trailer coordinates. */
static ServiceCenters service_centers(const unsigned char *trailer)
{
    Rotation rotation;
    __builtin_memcpy(&rotation, trailer + TRAILER_POSE, sizeof rotation);
    const Point origin = read_point(trailer, TRAILER_POSITION);
    return (ServiceCenters){
        .fill = plus(origin, rotate((Point){0.0f, 1.250f, 0.650f}, rotation)),
        .dispense = plus(origin, rotate((Point){0.0f, 1.250f, -0.430f}, rotation)),
        .right = rotate((Point){1.0f, 0.0f, 0.0f}, rotation),
    };
}

static ServicePanel service_panel(ServiceCenters centers, float side)
{
    const Point outward = scale(centers.right, side);
    const Point offset = scale(outward, 1.341f);
    return (ServicePanel){
        .fill = plus(centers.fill, offset),
        .dispense = plus(centers.dispense, offset),
        .outward = outward,
    };
}

static ServicePanel panel_facing(ServiceCenters centers, Point position)
{
    const float side = dot(minus(position, centers.fill), centers.right);
    return service_panel(centers, side >= 0.0f ? 1.0f : -1.0f);
}

static float metre_distance(float squared)
{
    float result;
    __asm__("sqrtss %1, %0" : "=x"(result) : "x"(squared));
    return result;
}

/* The nearest socket chooses the action even when both are within arm's reach.
   Measure from standing hand height using the player's native ground position. */
static float operator_panel(ServicePanel *panel, ServiceCenters centers,
                            const unsigned char *world, int fill)
{
    if (world[PLAYER_ON_FOOT] != 1)
        return __builtin_inff();
    Point hand = read_point(world, PLAYER_POSITION);
    hand.y += 1.0f;
    *panel = panel_facing(centers, hand);
    const Point actual = minus(hand, fill ? panel->fill : panel->dispense);
    const Point other = minus(hand, fill ? panel->dispense : panel->fill);
    const float squared = dot(actual, actual);
    if (!(squared <= operator_reach*operator_reach &&
          squared <= dot(other, other) && dot(actual, panel->outward) >= -0.15f))
        return __builtin_inff();
    return metre_distance(squared);
}

static float hose_distance(Point socket, Point endpoint, Point outward)
{
    const Point delta = minus(endpoint, socket);
    const float squared = dot(delta, delta);
    /* The endpoint needs to be on the service side with room for its body. */
    if (!(squared <= hose_reach*hose_reach && dot(delta, outward) >= -0.5f))
        return __builtin_inff();
    return metre_distance(squared);
}

static Point machine_endpoint(const unsigned char *machine)
{
    Point point = read_point(machine, MACHINE_POSITION);
    point.y += 0.8f;
    return point;
}

static Point trailer_endpoint(const unsigned char *trailer)
{
    Point point = read_point(trailer, TRAILER_POSITION);
    point.y += 0.8f;
    return point;
}

RSG_WIN RSG_PRIVATE int rsg_machine_fuel_allowed(const void *source, const void *machine,
                                                const unsigned char *world)
{
    if (!rsg_is_custom_tanker(source))
        return 1;
    if (world[PLAYER_ON_FOOT] != 1) {
        MachineFuelChoice choice;
        /* The cab path only echoes the trailer index. Check its chosen vehicle. */
        rsg_native_machine_selector(&choice, world, 0, source);
        if (!choice.present)
            return 0;
        const unsigned char *machines;
        __builtin_memcpy(&machines, world + MACHINES_POINTER, sizeof machines);
        return machine == machines + choice.machine_index*MACHINE_SIZE;
    }
    ServicePanel panel;
    return __builtin_isfinite(operator_panel(&panel, service_centers(source), world, 0)) &&
           __builtin_isfinite(hose_distance(panel.dispense, machine_endpoint(machine), panel.outward));
}

RSG_WIN RSG_PRIVATE float rsg_dispense_operator_score(const void *source, const void *world)
{
    if (!rsg_is_custom_tanker(source))
        return -1.0f;
    /* Native range check uses 4 m; this score already uses actual hand reach. */
    ServicePanel panel;
    return operator_panel(&panel, service_centers(source), world, 0);
}

RSG_WIN RSG_PRIVATE float rsg_trailer_recipient_score(const void *source, const void *receiver,
                                                     const void *world)
{
    const int custom_receiver = rsg_is_custom_tanker(receiver);
    ServicePanel panel;
    if (!rsg_is_custom_tanker(source)) {
        if (!custom_receiver)
            return -1.0f;
        if (!__builtin_isfinite(operator_panel(&panel, service_centers(receiver), world, 1)))
            return __builtin_inff();
        return hose_distance(panel.fill, trailer_endpoint(source), panel.outward);
    }
    if (!__builtin_isfinite(operator_panel(&panel, service_centers(source), world, 0)))
        return __builtin_inff();
    const Point endpoint = custom_receiver
        ? panel_facing(service_centers(receiver), panel.dispense).fill
        : trailer_endpoint(receiver);
    return hose_distance(panel.dispense, endpoint, panel.outward);
}

RSG_WIN RSG_PRIVATE int rsg_trailer_fuel_allowed(const void *source, const void *receiver,
                                                const void *world)
{
    return __builtin_isfinite(rsg_trailer_recipient_score(source, receiver, world));
}

static float horizontal_distance_squared(Point a, Point b)
{
    Point delta = minus(a, b);
    delta.y = 0.0f;
    return dot(delta, delta);
}

RSG_WIN RSG_PRIVATE float rsg_depot_candidate_score(const void *target, const void *world,
                                                    const Point *depot)
{
    if (!rsg_is_custom_tanker(target))
        return -1.0f;

    const ServiceCenters centers = service_centers(target);
    /* The game offers yard fueling first. Reserve the red outlet so the
       player can still dispense to nearby equipment while parked here. */
    ServicePanel panel;
    if (__builtin_isfinite(operator_panel(&panel, centers, world, 0)))
        return __builtin_inff();

    /* The yard already checks that the on-foot operator is near the pump.
       Use the native horizontal reach from the trailer or either inlet. */
    const float center = horizontal_distance_squared(read_point(target, TRAILER_POSITION), *depot);
    const float left = horizontal_distance_squared(service_panel(centers, -1.0f).fill, *depot);
    const float right = horizontal_distance_squared(service_panel(centers, 1.0f).fill, *depot);
    const float inlet = left < right ? left : right;
    return metre_distance(inlet < center ? inlet : center);
}

/* Called only for a marked tanker. The original option and score layout
   remain visible to the selector shared by the HUD and action input. */
RSG_WIN RSG_PRIVATE void rsg_select_machine_from_tanker(MachineFuelChoice *result,
                                                     const unsigned char *world,
                                                     size_t tanker_index,
                                                     const unsigned char *tanker)
{
    result->present = 0;
    ServicePanel panel;
    const float player_distance = operator_panel(&panel, service_centers(tanker), world, 0);
    if (!__builtin_isfinite(player_distance))
        return;

    const unsigned char *machines;
    size_t count;
    __builtin_memcpy(&machines, world + MACHINES_POINTER, sizeof machines);
    __builtin_memcpy(&count, world + MACHINES_LENGTH, sizeof count);
    float closest = __builtin_inff();
    for (size_t i = 0; i < count; ++i) {
        const unsigned char *machine = machines + i*MACHINE_SIZE;
        float fuel;
        __builtin_memcpy(&fuel, machine + MACHINE_FUEL_FRACTION, sizeof fuel);
        if (machine[MACHINE_ELECTRIC] || !(fuel < 0.999f))
            continue;

        const float distance = hose_distance(panel.dispense, machine_endpoint(machine), panel.outward);
        if (distance < closest) {
            closest = distance;
            *result = (MachineFuelChoice){1, tanker_index, i, player_distance + distance};
        }
    }
}
