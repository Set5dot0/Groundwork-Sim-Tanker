#ifndef READY_SET_GAS_TRAILER_IDENTITY_H
#define READY_SET_GAS_TRAILER_IDENTITY_H

#include <stddef.h>

#define RSG_WIN __attribute__((ms_abi))
#define RSG_PRIVATE __attribute__((visibility("hidden")))

#define RSG_TRAILER_ID_PREFIX "ready-set-gas-"
#define RSG_TRAILER_ID_PREFIX_LENGTH (sizeof(RSG_TRAILER_ID_PREFIX) - 1u)
#define RSG_TRAILER_ID_OFFSET 0x40
#define RSG_TRAILER_KIND_OFFSET 0x230
#define RSG_FUEL_TRAILER_KIND 2

int RSG_WIN RSG_PRIVATE rsg_is_custom_tanker(const void *trailer);

#endif
