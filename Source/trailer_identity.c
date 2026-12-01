#include "trailer_identity.h"

typedef struct {
    size_t capacity;
    const unsigned char *bytes;
    size_t length;
} NativeOwnedString;

_Static_assert(sizeof(NativeOwnedString) == 24, "x64 native String layout required");

int RSG_WIN RSG_PRIVATE rsg_is_custom_tanker(const void *state)
{
    const unsigned char *trailer = state;
    if (!trailer || trailer[RSG_TRAILER_KIND_OFFSET] != RSG_FUEL_TRAILER_KIND)
        return 0;

    const NativeOwnedString *identity = (const void *)(trailer + RSG_TRAILER_ID_OFFSET);
    if (!identity->bytes || identity->length <= RSG_TRAILER_ID_PREFIX_LENGTH ||
        identity->length > identity->capacity)
        return 0;

    static const char prefix[] = RSG_TRAILER_ID_PREFIX;
    for (size_t i = 0; i < RSG_TRAILER_ID_PREFIX_LENGTH; ++i) {
        if (identity->bytes[i] != (unsigned char)prefix[i])
            return 0;
    }
    return 1;
}
