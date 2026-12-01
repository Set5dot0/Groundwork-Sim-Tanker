#include <stddef.h>
#include <stdint.h>
#include "trailer_identity.h"

typedef struct {
    const char *class_name;
    size_t class_name_length;
    const char *description;
    size_t description_length;
    int64_t price;
    uint32_t power_kw, upkeep, mass_kg;
    uint8_t group, subtype;
    uint16_t options;
} StoreRow;

_Static_assert(sizeof(StoreRow) == 0x38, "native dealer record stride");
_Static_assert(offsetof(StoreRow, price) == 0x20, "native price ABI");
_Static_assert(offsetof(StoreRow, group) == 0x34, "native group ABI");
_Static_assert(offsetof(StoreRow, subtype) == 0x35, "native subtype ABI");

const char RSG_PRIVATE rsg_dealer_title[] = "Ready-Set-Gas Semi";
StoreRow RSG_PRIVATE rsg_dealer_row;
/* The pointer fields must be assigned in the mapped image, after relocation. */
static unsigned char row_initialized;

RSG_WIN RSG_PRIVATE const StoreRow *rsg_dealer_row_get(void)
{
    if (__atomic_load_n(&row_initialized, __ATOMIC_ACQUIRE) == 2)
        return &rsg_dealer_row;

    unsigned char expected = 0;
    if (__atomic_compare_exchange_n(&row_initialized, &expected, 1, 0,
                                    __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        static const char category[] = "SEMI FUEL TANKER";
        static const char description[] =
            "Carry 25,000 L in a 45-foot tanker. Connect it to a fifth-wheel tractor.";
        rsg_dealer_row = (StoreRow){
            .class_name = category,
            .class_name_length = sizeof(category) - 1,
            .description = description,
            .description_length = sizeof(description) - 1,
            .price = 35000,
            .upkeep = 26,
            .mass_kg = 7600,
            .group = 3,
            .subtype = 1,
        };
        __atomic_store_n(&row_initialized, 2, __ATOMIC_RELEASE);
    } else {
        while (__atomic_load_n(&row_initialized, __ATOMIC_ACQUIRE) != 2)
            __asm__ volatile ("pause");
    }
    return &rsg_dealer_row;
}

size_t RSG_WIN RSG_PRIVATE rsg_insert_dealer_row(const StoreRow **rows, size_t length, size_t capacity,
                                               const StoreRow *stock_fuel_row)
{
    if (!rows || length >= capacity || !length)
        return length;
    const StoreRow *tanker = rsg_dealer_row_get();
    int includes_stock_fuel = 0;
    for (size_t i = 0; i < length; ++i) {
        if (rows[i] == tanker)
            return length;
        if (rows[i] == stock_fuel_row)
            includes_stock_fuel = 1;
    }
    if (!includes_stock_fuel)
        return length;
    for (size_t i = length; i > 0; --i)
        rows[i] = rows[i - 1];
    rows[0] = tanker;
    return length + 1;
}
