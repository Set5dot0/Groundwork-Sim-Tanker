#include <stddef.h>
#include <stdint.h>

#define NATIVE __attribute__((ms_abi, visibility("hidden")))
#define PRIVATE __attribute__((visibility("hidden")))

typedef struct {
    uint64_t tag;
    uint64_t *strong_reference;
    uint64_t tail;
} ImageHandle;

typedef struct {
    size_t capacity;
    const char *data;
    size_t length;
} BorrowedString;

typedef struct {
    int64_t name_offset;
    size_t name_length;
    int64_t data_offset;
    size_t data_length;
} EmbeddedAsset;

typedef struct {
    uint16_t product;
    uint16_t path_length;
    char path[48];
} StoreIcon;

_Static_assert(sizeof(ImageHandle) == 24, "native Image handle width");
_Static_assert(offsetof(ImageHandle, strong_reference) == 8, "native Image strong pointer");
_Static_assert(sizeof(EmbeddedAsset) == 32, "embedded resource stride");

extern void NATIVE store_icons_load_image(ImageHandle *, const void *, BorrowedString *);
extern void NATIVE store_icons_drop_arc(uint64_t **);
extern const unsigned char PRIVATE quarry_asset_table[];
extern const unsigned char PRIVATE quarry_asset_table_end[];

#define ICON(product, path) {product, sizeof(path) - 1, path}
static const StoreIcon icons[] = {
    ICON(0x0200, "ui/store-cards/orange-road-coupe.png"),
    ICON(0x0300, "ui/store-cards/paydirt-cabinet.png"),
    ICON(0x0103, "ui/store-cards/ready-set-gas-semi.png"),
    ICON(0x8102, "ui/store-cards/quarry-side-dump.png"),
};

static ImageHandle cards[sizeof icons / sizeof icons[0]];
static uint8_t in_use;
static const void *owner;

static void lock_cards(void)
{
    while (__atomic_test_and_set(&in_use, __ATOMIC_ACQUIRE))
        __asm__ volatile("pause");
}

static int strong_handle(const ImageHandle *image)
{
    return (image->tag & 0xff) == 0 && image->strong_reference;
}

static int has_card_asset(const StoreIcon *icon)
{
    for (const unsigned char *record = quarry_asset_table; record < quarry_asset_table_end;
         record += sizeof(EmbeddedAsset)) {
        const EmbeddedAsset *asset = (const EmbeddedAsset *)record;
        if (asset->name_length != icon->path_length)
            continue;
        const char *name = (const char *)record + asset->name_offset;
        size_t i = 0;
        while (i < icon->path_length && name[i] == icon->path[i])
            ++i;
        if (i == icon->path_length)
            return 1;
    }
    return 0;
}

void NATIVE store_icons_preload(const void *server)
{
    if (!server)
        return;
    lock_cards();
    if (owner != server) {
        for (size_t i = 0; i < sizeof icons / sizeof icons[0]; ++i) {
            ImageHandle *card = &cards[i];
            if (strong_handle(card) &&
                __atomic_fetch_sub(card->strong_reference, 1, __ATOMIC_ACQ_REL) == 1)
                store_icons_drop_arc(&card->strong_reference);
            *card = (ImageHandle){0};
            if (has_card_asset(&icons[i])) {
                BorrowedString path = {0, icons[i].path, icons[i].path_length};
                store_icons_load_image(card, server, &path);
            }
        }
        owner = server;
    }
    __atomic_clear(&in_use, __ATOMIC_RELEASE);
}

int NATIVE store_icons_clone(ImageHandle *out, uint16_t product)
{
    for (size_t i = 0; i < sizeof icons / sizeof icons[0]; ++i) {
        if (icons[i].product != product)
            continue;
        lock_cards();
        ImageHandle *card = &cards[i];
        const int found = strong_handle(card);
        if (found) {
            __atomic_fetch_add(card->strong_reference, 1, __ATOMIC_RELAXED);
            *out = *card;
        }
        __atomic_clear(&in_use, __ATOMIC_RELEASE);
        return found;
    }
    return 0;
}
