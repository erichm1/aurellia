-- Aurellia: reference schema (SQLite 3.38+, the local database)
--
-- This is the design to approve. From Phase 1 on, Django migrations are the
-- source of truth and each phase adds only the tables it needs. Because Django
-- generates the DDL, the same models can move to PostgreSQL later.
--
-- Every connection must set:
--   PRAGMA foreign_keys = ON;  PRAGMA journal_mode = WAL;  PRAGMA busy_timeout = 5000;
-- Write transactions start with BEGIN IMMEDIATE.
--
-- Conventions
--   *_bp   basis points: 10000 = 100% (chance) or 1.0x (multiplier)
--   *_ppm  parts per million (loot needs the finer grain)
--   Timestamps are UTC text; JSON is text checked by json_valid.
--   AUTOINCREMENT everywhere, so a deleted item's id is never reused in a ledger.
--   Tile data lives in versioned map files; the DB holds metadata and logic.
--
-- Built differently in Phase 3 (see server/apps/items and server/apps/world):
--   Items have no weight, and bags cannot hold other bags. A worn backpack adds
--   slots, so items.container_id and the CONTAINER kind do not exist.
--   Items on the ground live in the game's memory only, not in the items table.
--
-- Built differently in Phase 4 (see server/apps/staff and server/apps/liveops):
--   What a role allows is in server/apps/staff/roles.py, not in tables, so the
--   panel cannot widen it. Punishments are always for the whole account.
--   server_commands and server_status connect the panel to the running game.
--   server_settings and scheduled_tasks do not exist yet; they come when needed.
--
-- Built differently in Phase 5 (see server/apps/world and server/apps/characters):
--   Quests, ways, chests and dungeon rules are edited in the files in content.
--   Their stages, goals, rewards and contents are JSON in the row they belong to
--   instead of tables of their own, and character_quests holds the counts of the
--   current stage.
--   Which copy of a dungeon somebody is in lives in the game's memory only.
--
-- Added on request, not part of the approved design:
--   items.tier and items.enchants. The rules for both, for the wheel of destiny
--   and for the store are JSON in game_rules (key, data), read from content.
--   spells.mastery: the attribute that has to be mastered for an ultimate spell.
--   accounts.crowns, with crown_ledger, append-only like the other ledgers.
--   characters.boosts: what was bought in the store, until when.
--   market_offers and market_parcels: what is offered has left its owner, and
--   what was sold or bought waits as a parcel until they collect it.
--   guilds and guild_members (one guild per character). Invitations and groups
--   live in the game's memory only.
--   chat_messages.to_name for private messages; channels are in game/protocol.py.
--   characters.passives: what somebody learned in the passive tree and the gems in
--   its sockets, as JSON. Points are counted from the level, never stored.
--   The passive tree and elite monsters are JSON in game_rules, read from content.
--
-- Built differently in Phase 6 (see server/apps/items and server/apps/characters):
--   Refining, rarity, evolution, affixes and gems are columns of items (plus,
--   rarity, stage, affixes, gems). The rules for them are JSON in game_rules.
--   character_pets has the pets; characters.ascension and peak_level the ascensions.
--   How much ore a vein still has lives in the game's memory only.
--
-- Built differently in Phase 7 (see server/apps/liveops and server/apps/world):
--   timers has one row for each boss that is away and when it is back, so
--   that a restart does not bring it back early.
--   boss_kills and boss_contributions keep every victory, what each fighter did
--   and the rank it earned.
--   Raids, reward ranks and what healing and damage taken count are JSON in
--   game_rules, read from content/raids.json. Which raid is going on lives in
--   the game's memory; after a restart it begins again for the time it has left.
--
-- Built differently in Phase 8 (see server/apps/liveops and server/apps/characters):
--   upkeep is one row with the planned restarts, how often to back up, whether the
--   computer plays, what selling at once pays, and how many monsters there are in
--   caves (monster_density, in percent), and whether players can attack each other
--   (pvp is OFF, OPEN or HARDCORE) and from which level (pvp_level). Backups are files, not rows.
--   server_settings and scheduled_tasks were never needed.
--
-- Added on request during Phase 8:
--   accounts.cpu: the class of a character that the computer plays, one for each.
--   Their items and gold are stored, but not written into the ledgers.
--   items.level: the item level of rare equipment.
--   items.place 3: backpacks and bags carried next to the one that is worn. What is
--   in the one at slot N has the slots from N * 20 on in place 0.
--   characters.autosell and characters.book: what somebody sells by itself, and
--   what they have killed, with marks, favorites and what they follow, as JSON.
--   Steps and points of the bestiary are counted from the kills, never stored.
--   The rules of the bestiary and of echo raids are JSON in game_rules.
--   characters.learned: keys of the spells that have been put on the action bar by
--   themselves, as JSON, so that none comes back after it was taken off.
--   characters.trials: how far somebody is in the great quests, as JSON: the bosses
--   beaten, since when, and how often the last one. characters.endurance: the
--   furthest room cleared. The rules of both are JSON in game_rules.
--   characters.packs: how somebody has arranged their backpacks and bags, as JSON:
--   order, which lies inside which, names and what they are for. Only the look: the
--   things in them stay in the slots of their backpack.
--   characters.wheel: points in each side of the wheel of destiny, as JSON. How many
--   there are to spend is counted from the level, never stored.
--   spells.words is never null, but may be empty; the publisher checks that no two are alike.

-- ===================================================================== AUTH

CREATE TABLE accounts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    username           TEXT COLLATE NOCASE NOT NULL UNIQUE,
    email              TEXT COLLATE NOCASE NOT NULL UNIQUE,
    password_hash      TEXT NOT NULL,                       -- Argon2id
    email_verified_at  TEXT,
    is_active          BOOLEAN NOT NULL DEFAULT TRUE CHECK (is_active IN (0, 1)),
    max_characters     INTEGER NOT NULL DEFAULT 8 CHECK (max_characters BETWEEN 1 AND 50),
    last_login_at      TEXT,
    vip_points         INTEGER NOT NULL DEFAULT 0 CHECK (vip_points >= 0), -- from achievements and the store; the levels are in content/vip.json
    created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE account_tokens (                               -- email verify / password reset
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    purpose     TEXT NOT NULL CHECK (purpose IN ('VERIFY_EMAIL','RESET_PASSWORD')),
    token_hash  BLOB NOT NULL UNIQUE,                       -- raw token is only ever emailed
    expires_at  TEXT NOT NULL,
    used_at     TEXT
);

CREATE TABLE refresh_tokens (                               -- rotated on every use
    id          TEXT PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    family_id   TEXT NOT NULL,                              -- reuse of a spent token revokes the family
    token_hash  BLOB NOT NULL UNIQUE,
    issued_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  TEXT NOT NULL,
    used_at     TEXT,
    revoked_at  TEXT,
    ip          TEXT,
    user_agent  TEXT
);
CREATE INDEX refresh_tokens_account_id_idx ON refresh_tokens (account_id);
CREATE INDEX refresh_tokens_family_id_idx ON refresh_tokens (family_id);

CREATE TABLE login_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  INTEGER REFERENCES accounts ON DELETE SET NULL,
    succeeded   BOOLEAN NOT NULL CHECK (succeeded IN (0, 1)),
    ip          TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX login_events_account_id_created_at_idx ON login_events (account_id, created_at DESC);
CREATE INDEX login_events_ip_created_at_idx ON login_events (ip, created_at DESC);

-- ===================================================================== RBAC

CREATE TABLE roles (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    key   TEXT NOT NULL UNIQUE,                             -- PLAYER, TUTOR, GM, CM, GOD
    rank  INTEGER NOT NULL UNIQUE                           -- staff cannot act on an equal or higher rank
);

CREATE TABLE permissions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    key          TEXT NOT NULL UNIQUE,                      -- e.g. player.ban, rates.edit, godmode.toggle
    description  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE role_permissions (
    role_id        INTEGER NOT NULL REFERENCES roles ON DELETE CASCADE,
    permission_id  INTEGER NOT NULL REFERENCES permissions ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE account_roles (
    account_id  INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    role_id     INTEGER NOT NULL REFERENCES roles ON DELETE RESTRICT,
    granted_by  INTEGER REFERENCES accounts ON DELETE SET NULL,
    granted_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (account_id, role_id)
);

-- ==================================================================== WORLD

CREATE TABLE maps (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key        TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('OVERWORLD','CAVE','DUNGEON')),
    width      INTEGER NOT NULL CHECK (width > 0),
    height     INTEGER NOT NULL CHECK (height > 0),
    floor_min  INTEGER NOT NULL DEFAULT 0,                  -- negative = underground
    floor_max  INTEGER NOT NULL DEFAULT 0,
    file_path  TEXT NOT NULL,
    checksum   TEXT NOT NULL,                               -- client and server must agree on it
    CHECK (floor_min <= floor_max)
);

CREATE TABLE zones (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id  INTEGER NOT NULL REFERENCES maps ON DELETE CASCADE,
    key     TEXT NOT NULL UNIQUE,
    kind    TEXT NOT NULL CHECK (kind IN ('SAFE','TOWN','DEPOT','PVP','NO_LOGOUT','JAIL','QUEST')),
    x1 INTEGER NOT NULL, y1 INTEGER NOT NULL,
    x2 INTEGER NOT NULL, y2 INTEGER NOT NULL,
    z       INTEGER NOT NULL,
    CHECK (x1 <= x2 AND y1 <= y2)
);
CREATE INDEX zones_map_id_z_idx ON zones (map_id, z);

CREATE TABLE towns (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    map_id  INTEGER NOT NULL REFERENCES maps ON DELETE RESTRICT,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL -- respawn tile
);

-- ================================================================ VOCATIONS

CREATE TABLE stats (                                        -- everything gear, gems and affixes can modify
    key   TEXT PRIMARY KEY,                                 -- STRENGTH, FIRE_DAMAGE, LIFE_LEECH, ICE_RESIST...
    kind  TEXT NOT NULL CHECK (kind IN ('ATTRIBUTE','DAMAGE','RESIST','LEECH','UTILITY')),
    UNIQUE (key, kind)
);

CREATE TABLE vocations (                                    -- one row per class per tier
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    key                  TEXT NOT NULL UNIQUE,
    name                 TEXT NOT NULL,
    tier                 INTEGER NOT NULL CHECK (tier BETWEEN 1 AND 3),
    promotes_from_id     INTEGER REFERENCES vocations ON DELETE RESTRICT,
    required_level       INTEGER NOT NULL DEFAULT 1 CHECK (required_level >= 1),
    promotion_quest_id   INTEGER REFERENCES quests ON DELETE RESTRICT,
    promotion_gold       INTEGER NOT NULL DEFAULT 0 CHECK (promotion_gold >= 0),
    hp_per_level         INTEGER NOT NULL,
    mp_per_level         INTEGER NOT NULL,
    hp_regen_per_10s     INTEGER NOT NULL,
    mp_regen_per_10s     INTEGER NOT NULL,
    death_loss_bp        INTEGER NOT NULL CHECK (death_loss_bp BETWEEN 0 AND 10000),
    attribute_scaling    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(attribute_scaling)), -- {"STRENGTH": 1.2, ...} damage multipliers
    CHECK ((tier = 1) = (promotes_from_id IS NULL))
);

-- =============================================================== CHARACTERS

CREATE TABLE characters (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id        INTEGER NOT NULL REFERENCES accounts ON DELETE RESTRICT,
    name              TEXT COLLATE NOCASE NOT NULL UNIQUE,
    vocation_id       INTEGER NOT NULL REFERENCES vocations ON DELETE RESTRICT,
    ascension_tier    INTEGER NOT NULL DEFAULT 1 CHECK (ascension_tier BETWEEN 1 AND 4),
    level             INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    xp                INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    hp                INTEGER NOT NULL CHECK (hp >= 0),
    mp                INTEGER NOT NULL CHECK (mp >= 0),
    stamina_seconds   INTEGER NOT NULL DEFAULT 151200 CHECK (stamina_seconds >= 0),
    attribute_points  INTEGER NOT NULL DEFAULT 0 CHECK (attribute_points >= 0),
    gold              INTEGER NOT NULL DEFAULT 0 CHECK (gold >= 0),
    bank_gold         INTEGER NOT NULL DEFAULT 0 CHECK (bank_gold >= 0),
    town_id           INTEGER NOT NULL REFERENCES towns ON DELETE RESTRICT,
    map_id            INTEGER NOT NULL REFERENCES maps ON DELETE RESTRICT,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    look              TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(look)),
    lease_token       TEXT,                                 -- game process that may write this row
    lease_expires_at  TEXT,
    created_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at      TEXT,
    deleted_at        TEXT
);
CREATE INDEX characters_account_id_idx ON characters (account_id) WHERE deleted_at IS NULL;
CREATE INDEX characters_level_xp_idx ON characters (level DESC, xp DESC);
CREATE UNIQUE INDEX one_online_character_per_account ON characters (account_id) WHERE lease_token IS NOT NULL;

CREATE TABLE character_attributes (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    stat_key      TEXT NOT NULL,
    stat_kind     TEXT NOT NULL DEFAULT 'ATTRIBUTE' CHECK (stat_kind = 'ATTRIBUTE'),
    base_value    INTEGER NOT NULL DEFAULT 10 CHECK (base_value >= 0),
    cap_override  BOOLEAN NOT NULL DEFAULT FALSE CHECK (cap_override IN (0, 1)), -- needs attributes.override_cap; always audited
    PRIMARY KEY (character_id, stat_key),
    FOREIGN KEY (stat_key, stat_kind) REFERENCES stats (key, kind),
    CONSTRAINT attribute_hard_cap CHECK (base_value <= 3000 OR cap_override)
);
-- base + gear + gems + buffs is clamped to 3000 by the game server too; a
-- CHECK cannot see that total.

CREATE TABLE character_skills (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    skill         TEXT NOT NULL CHECK (skill IN ('MELEE','SWORD','AXE','CLUB','DISTANCE','SHIELDING','MAGIC')),
    level         INTEGER NOT NULL DEFAULT 10 CHECK (level >= 0),
    progress      INTEGER NOT NULL DEFAULT 0 CHECK (progress >= 0), -- tries, or mana spent for MAGIC
    PRIMARY KEY (character_id, skill)
);

CREATE TABLE punishments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kind          TEXT NOT NULL CHECK (kind IN ('BAN','MUTE','JAIL')),
    account_id    INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    character_id  INTEGER REFERENCES characters ON DELETE CASCADE, -- NULL = whole account
    reason        TEXT NOT NULL,
    issued_by     INTEGER REFERENCES accounts ON DELETE SET NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at    TEXT,                                     -- NULL = permanent
    lifted_at     TEXT,
    lifted_by     INTEGER REFERENCES accounts ON DELETE SET NULL
);
CREATE INDEX punishments_account_id_idx ON punishments (account_id) WHERE lifted_at IS NULL;

-- ==================================================================== ITEMS

CREATE TABLE rarities (
    key              TEXT PRIMARY KEY,                      -- COMMON ... MYTHIC
    rank             INTEGER NOT NULL UNIQUE,
    affix_count      INTEGER NOT NULL CHECK (affix_count >= 0),
    roll_weight      INTEGER NOT NULL CHECK (roll_weight >= 0),
    stat_multiplier_bp  INTEGER NOT NULL CHECK (stat_multiplier_bp > 0)
);

CREATE TABLE item_defs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    key             TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('EQUIPMENT','CONTAINER','CONSUMABLE','RUNE','GEM','MATERIAL','KEY','TOOL','QUEST')),
    equip_slot      TEXT CHECK (equip_slot IN ('HEAD','NECK','CHEST','LEGS','FEET','MAIN_HAND','OFF_HAND','TWO_HAND','RING','AMMO','BACKPACK')),
    weapon_skill    TEXT CHECK (weapon_skill IN ('MELEE','SWORD','AXE','CLUB','DISTANCE','SHIELDING','MAGIC')),
    level_required  INTEGER NOT NULL DEFAULT 1 CHECK (level_required >= 1),
    max_stack       INTEGER NOT NULL DEFAULT 1 CHECK (max_stack >= 1),
    container_size  INTEGER CHECK (container_size > 0),
    max_sockets     INTEGER NOT NULL DEFAULT 0 CHECK (max_sockets BETWEEN 0 AND 4),
    can_forge       BOOLEAN NOT NULL DEFAULT FALSE CHECK (can_forge IN (0, 1)),
    weight          INTEGER NOT NULL DEFAULT 0 CHECK (weight >= 0),
    npc_value       INTEGER NOT NULL DEFAULT 0 CHECK (npc_value >= 0),
    use_effect      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(use_effect)), -- potions, runes
    sprite          TEXT NOT NULL,
    CHECK ((kind = 'CONTAINER') = (container_size IS NOT NULL)),
    CHECK (kind <> 'EQUIPMENT' OR (equip_slot IS NOT NULL AND max_stack = 1)),
    CHECK (kind = 'EQUIPMENT' OR (max_sockets = 0 AND NOT can_forge))
);

CREATE TABLE item_def_stats (
    item_def_id  INTEGER NOT NULL REFERENCES item_defs ON DELETE CASCADE,
    stat_key     TEXT NOT NULL REFERENCES stats ON DELETE RESTRICT,
    value        INTEGER NOT NULL,
    PRIMARY KEY (item_def_id, stat_key)
);

CREATE TABLE item_def_vocations (                           -- no rows = any class; a tier-1 row covers its promotions
    item_def_id  INTEGER NOT NULL REFERENCES item_defs ON DELETE CASCADE,
    vocation_id  INTEGER NOT NULL REFERENCES vocations ON DELETE CASCADE,
    PRIMARY KEY (item_def_id, vocation_id)
);

CREATE TABLE items (                                        -- one row per stack or unique item: exactly one location
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    item_def_id     INTEGER NOT NULL REFERENCES item_defs ON DELETE RESTRICT,
    quantity        INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    location        TEXT NOT NULL CHECK (location IN ('EQUIPPED','INVENTORY','DEPOT','CONTAINER','GROUND')),
    character_id    INTEGER REFERENCES characters ON DELETE RESTRICT,
    container_id    INTEGER REFERENCES items ON DELETE RESTRICT,
    slot            INTEGER CHECK (slot >= -1),             -- -1 is a parking spot used only inside a swap transaction
    map_id          INTEGER REFERENCES maps ON DELETE RESTRICT,
    x INTEGER, y INTEGER, z INTEGER,
    rarity          TEXT NOT NULL DEFAULT 'COMMON' REFERENCES rarities ON DELETE RESTRICT,
    upgrade_level   INTEGER NOT NULL DEFAULT 0 CHECK (upgrade_level BETWEEN 0 AND 15),
    evolution_tier  INTEGER NOT NULL DEFAULT 1 CHECK (evolution_tier BETWEEN 1 AND 4), -- 4 = Awakened
    is_bound        BOOLEAN NOT NULL DEFAULT FALSE CHECK (is_bound IN (0, 1)),
    is_test         BOOLEAN NOT NULL DEFAULT FALSE CHECK (is_test IN (0, 1)), -- staff-spawned; cannot be traded, sold or forged
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT item_has_one_location CHECK (
        CASE location
            WHEN 'CONTAINER' THEN container_id IS NOT NULL AND slot IS NOT NULL
                                  AND character_id IS NULL AND map_id IS NULL
            WHEN 'GROUND'    THEN map_id IS NOT NULL AND x IS NOT NULL AND y IS NOT NULL AND z IS NOT NULL
                                  AND character_id IS NULL AND container_id IS NULL AND slot IS NULL
            ELSE character_id IS NOT NULL AND slot IS NOT NULL
                 AND container_id IS NULL AND map_id IS NULL
        END),
    CHECK (container_id <> id),
    CONSTRAINT one_item_per_character_slot UNIQUE (character_id, location, slot),
    CONSTRAINT one_item_per_container_slot UNIQUE (container_id, slot)
);
CREATE INDEX items_item_def_id_idx ON items (item_def_id);
CREATE INDEX items_map_id_idx ON items (map_id) WHERE location = 'GROUND';

CREATE TABLE affix_defs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    key              TEXT NOT NULL UNIQUE,
    stat_key         TEXT NOT NULL REFERENCES stats ON DELETE RESTRICT,
    min_rarity       TEXT NOT NULL REFERENCES rarities ON DELETE RESTRICT,
    value_min        INTEGER NOT NULL,
    value_max        INTEGER NOT NULL,
    roll_weight      INTEGER NOT NULL CHECK (roll_weight > 0),
    CHECK (value_min <= value_max)
);

CREATE TABLE item_affixes (
    item_id      INTEGER NOT NULL REFERENCES items ON DELETE CASCADE,
    affix_def_id INTEGER NOT NULL REFERENCES affix_defs ON DELETE RESTRICT,
    value        INTEGER NOT NULL,
    PRIMARY KEY (item_id, affix_def_id)
);

-- ===================================================================== GEMS

CREATE TABLE gem_defs (
    item_def_id        INTEGER PRIMARY KEY REFERENCES item_defs ON DELETE CASCADE,
    family             TEXT NOT NULL,                       -- RUBY, SAPPHIRE...
    grade              INTEGER NOT NULL CHECK (grade >= 1),
    stat_key           TEXT NOT NULL REFERENCES stats ON DELETE RESTRICT,
    value              INTEGER NOT NULL,
    combine_count      INTEGER NOT NULL DEFAULT 3 CHECK (combine_count >= 2),
    combine_success_bp INTEGER NOT NULL DEFAULT 10000 CHECK (combine_success_bp BETWEEN 0 AND 10000),
    shatter_bp         INTEGER NOT NULL DEFAULT 0 CHECK (shatter_bp BETWEEN 0 AND 10000),
    safe_removal_gold  INTEGER CHECK (safe_removal_gold >= 0), -- NULL = no guaranteed removal
    UNIQUE (family, grade)                                  -- combining yields grade + 1
);

CREATE TABLE item_sockets (                                 -- a row is a socket; NULL gem = empty
    item_id       INTEGER NOT NULL REFERENCES items ON DELETE CASCADE,
    socket_index  INTEGER NOT NULL CHECK (socket_index BETWEEN 0 AND 3),
    gem_def_id    INTEGER REFERENCES gem_defs ON DELETE RESTRICT,
    PRIMARY KEY (item_id, socket_index)
);

-- =========================================================== FORGE / EVOLVE

CREATE TABLE recipes (                                      -- shared cost + result model
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    key                 TEXT NOT NULL UNIQUE,
    kind                TEXT NOT NULL CHECK (kind IN ('CRAFT','MELT','UPGRADE','REROLL','EVOLVE')),
    gold_cost           INTEGER NOT NULL DEFAULT 0 CHECK (gold_cost >= 0),
    success_bp          INTEGER NOT NULL DEFAULT 10000 CHECK (success_bp BETWEEN 0 AND 10000),
    result_item_def_id  INTEGER REFERENCES item_defs ON DELETE RESTRICT,
    result_quantity     INTEGER NOT NULL DEFAULT 1 CHECK (result_quantity > 0),
    enabled             BOOLEAN NOT NULL DEFAULT TRUE CHECK (enabled IN (0, 1)),
    CHECK ((kind IN ('CRAFT','MELT')) = (result_item_def_id IS NOT NULL))
);

CREATE TABLE recipe_ingredients (
    recipe_id    INTEGER NOT NULL REFERENCES recipes ON DELETE CASCADE,
    item_def_id  INTEGER NOT NULL REFERENCES item_defs ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (recipe_id, item_def_id)
);

CREATE TABLE forge_levels (                                 -- odds for reaching +1 .. +15
    target_level  INTEGER PRIMARY KEY CHECK (target_level BETWEEN 1 AND 15),
    recipe_id     INTEGER NOT NULL REFERENCES recipes ON DELETE RESTRICT,
    success_bp    INTEGER NOT NULL CHECK (success_bp >= 0),
    fail_bp       INTEGER NOT NULL CHECK (fail_bp >= 0),    -- materials lost, item unchanged
    downgrade_bp  INTEGER NOT NULL CHECK (downgrade_bp >= 0),
    break_bp      INTEGER NOT NULL CHECK (break_bp >= 0),
    stat_bonus_bp INTEGER NOT NULL CHECK (stat_bonus_bp >= 0),
    CONSTRAINT forge_odds_total_100 CHECK (success_bp + fail_bp + downgrade_bp + break_bp = 10000)
);

CREATE TABLE pet_defs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    is_mount    BOOLEAN NOT NULL DEFAULT FALSE CHECK (is_mount IN (0, 1)),
    max_level   INTEGER NOT NULL CHECK (max_level >= 1),
    speed_bonus INTEGER NOT NULL DEFAULT 0,
    stats       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(stats)),
    sprite      TEXT NOT NULL
);

CREATE TABLE daily_progress (                               -- for the ranking in the staff panel
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    day           TEXT NOT NULL,                            -- by the server's clock
    xp            INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),         -- earned; what deaths cost is not taken off
    levels        INTEGER NOT NULL DEFAULT 0 CHECK (levels >= 0),     -- level-ups
    lost_xp       INTEGER NOT NULL DEFAULT 0 CHECK (lost_xp >= 0),    -- by dying
    lost_levels   INTEGER NOT NULL DEFAULT 0 CHECK (lost_levels >= 0),
    UNIQUE (character_id, day)
);
CREATE INDEX daily_progress_day_idx ON daily_progress (day);

CREATE TABLE character_deaths (                             -- not those of computer players
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    killer        TEXT NOT NULL,
    map           TEXT NOT NULL,
    level         INTEGER NOT NULL CHECK (level >= 0),      -- before it
    levels_lost   INTEGER NOT NULL DEFAULT 0 CHECK (levels_lost >= 0),
    xp_lost       INTEGER NOT NULL DEFAULT 0 CHECK (xp_lost >= 0),
    died_at       TEXT NOT NULL
);
CREATE INDEX character_deaths_character_idx ON character_deaths (character_id);

CREATE TABLE character_kills (                              -- players that somebody has killed; not those of computer players
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    victim        TEXT NOT NULL,
    level         INTEGER NOT NULL CHECK (level >= 0),      -- of the victim
    map           TEXT NOT NULL,
    unjust        INTEGER NOT NULL DEFAULT 0,               -- on an open world, without having been attacked
    xp            INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0), -- what it was worth on a hardcore world
    killed_at     TEXT NOT NULL
);
CREATE INDEX character_kills_character_idx ON character_kills (character_id);

CREATE TABLE character_achievements (                       -- every character earns them for itself
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    key           TEXT NOT NULL,                            -- in content/achievements.json
    earned_at     TEXT NOT NULL,
    UNIQUE (character_id, key)
);

CREATE TABLE account_achievements (                         -- once for the whole account
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id    INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    character_id  INTEGER REFERENCES characters ON DELETE SET NULL, -- the one that got there
    key           TEXT NOT NULL,
    earned_at     TEXT NOT NULL,
    UNIQUE (account_id, key)
);

CREATE TABLE character_pets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id    INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    pet_def_id      INTEGER NOT NULL REFERENCES pet_defs ON DELETE RESTRICT,
    nickname        TEXT,
    level           INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    xp              INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    evolution_tier  INTEGER NOT NULL DEFAULT 1 CHECK (evolution_tier BETWEEN 1 AND 4),
    is_active       BOOLEAN NOT NULL DEFAULT FALSE CHECK (is_active IN (0, 1))
);
CREATE INDEX character_pets_character_id_idx ON character_pets (character_id);

CREATE TABLE evolution_paths (                              -- exactly one subject: item, pet or player class
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    item_def_id       INTEGER REFERENCES item_defs ON DELETE CASCADE,
    pet_def_id        INTEGER REFERENCES pet_defs ON DELETE CASCADE,
    vocation_id       INTEGER REFERENCES vocations ON DELETE CASCADE,
    from_tier         INTEGER NOT NULL CHECK (from_tier BETWEEN 1 AND 3), -- always advances one tier
    required_level    INTEGER NOT NULL DEFAULT 1,           -- pet or character level
    required_upgrade  INTEGER NOT NULL DEFAULT 0 CHECK (required_upgrade BETWEEN 0 AND 15),
    recipe_id         INTEGER NOT NULL REFERENCES recipes ON DELETE RESTRICT,
    power_multiplier_bp  INTEGER NOT NULL CHECK (power_multiplier_bp >= 10000),
    resets_progress   BOOLEAN NOT NULL DEFAULT TRUE CHECK (resets_progress IN (0, 1)), -- back to +0 / level 1
    CHECK (((item_def_id IS NOT NULL) + (pet_def_id IS NOT NULL) + (vocation_id IS NOT NULL)) = 1),
    UNIQUE (item_def_id, from_tier),
    UNIQUE (pet_def_id, from_tier),
    UNIQUE (vocation_id, from_tier)
);

-- ========================================================= SPELLS / HOTKEYS

CREATE TABLE spells (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    key             TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    words           TEXT COLLATE NOCASE UNIQUE,             -- optional spoken incantation
    level_required  INTEGER NOT NULL DEFAULT 1,
    magic_required  INTEGER NOT NULL DEFAULT 0,
    mana_cost       INTEGER NOT NULL CHECK (mana_cost >= 0),
    cooldown_ms     INTEGER NOT NULL CHECK (cooldown_ms >= 0),
    group_cooldown  TEXT NOT NULL CHECK (group_cooldown IN ('ATTACK','HEALING','SUPPORT')),
    range_tiles     INTEGER NOT NULL DEFAULT 0,
    area            TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(area)),
    formula         TEXT NOT NULL CHECK (json_valid(formula))
);

CREATE TABLE spell_vocations (
    spell_id     INTEGER NOT NULL REFERENCES spells ON DELETE CASCADE,
    vocation_id  INTEGER NOT NULL REFERENCES vocations ON DELETE CASCADE,
    PRIMARY KEY (spell_id, vocation_id)
);

CREATE TABLE character_spells (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    spell_id      INTEGER NOT NULL REFERENCES spells ON DELETE CASCADE,
    PRIMARY KEY (character_id, spell_id)
);

CREATE TABLE character_hotkeys (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    ctrl          BOOLEAN NOT NULL DEFAULT FALSE CHECK (ctrl IN (0, 1)),
    shift         BOOLEAN NOT NULL DEFAULT FALSE CHECK (shift IN (0, 1)),
    key           TEXT NOT NULL CHECK (key IN ('',          -- '' is a button of the action bar without a key
        'F1','F2','F3','F4','F5','F6','F7','F8','F9','F10','F11','F12','0','1','2','3','4','5','6','7','8','9',
        'A','B','C','D','E','F','G','H','I','J','K','L','M','N','O','P','Q','R','S','T','U','V','W','X','Y','Z')),
    action        TEXT NOT NULL CHECK (action IN ('SPELL','USE_ITEM','EQUIP','MACRO')),
    spell_id      INTEGER REFERENCES spells ON DELETE CASCADE,
    item_def_id   INTEGER REFERENCES item_defs ON DELETE CASCADE, -- potion or rune: any matching stack
    item_id       INTEGER REFERENCES items ON DELETE CASCADE, -- equipment swap: that exact item
    macro         TEXT CHECK (json_valid(macro)),           -- short list of the actions above; no loops or conditions
    place         INTEGER CHECK (place BETWEEN 0 AND 35),   -- the button on the action bar; null is a key without one
    first         BOOLEAN NOT NULL DEFAULT FALSE,           -- of the list, only the first that is ready
    target_mode   TEXT NOT NULL DEFAULT 'NONE' CHECK (target_mode IN ('NONE','SELF','CURRENT_TARGET','CROSSHAIR')),
    UNIQUE (character_id, place),
    CHECK (key <> '' OR place IS NOT NULL),
    PRIMARY KEY (character_id, ctrl, shift, key),
    CHECK (ctrl OR shift OR key NOT IN ('W','A','S','D')),  -- movement
    CHECK (NOT ctrl OR key NOT IN ('N','T','W')),           -- browsers never hand these to a page
    CHECK (((spell_id IS NOT NULL) + (item_def_id IS NOT NULL) + (item_id IS NOT NULL) + (macro IS NOT NULL)) = 1),
    CHECK (CASE action WHEN 'SPELL' THEN spell_id IS NOT NULL
                       WHEN 'USE_ITEM' THEN item_def_id IS NOT NULL
                       WHEN 'EQUIP' THEN item_id IS NOT NULL
                       ELSE macro IS NOT NULL END)
);

-- ======================================================== MONSTERS / BOSSES

CREATE TABLE monster_defs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    key              TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    level            INTEGER NOT NULL CHECK (level >= 1),
    hp_max           INTEGER NOT NULL CHECK (hp_max > 0),
    xp_reward        INTEGER NOT NULL CHECK (xp_reward >= 0),
    step_ms          INTEGER NOT NULL CHECK (step_ms >= 100),
    aggro_range      INTEGER NOT NULL DEFAULT 7,
    leash_range      INTEGER NOT NULL DEFAULT 20,
    preferred_range  INTEGER NOT NULL DEFAULT 1,            -- >1 keeps its distance
    flee_hp_bp       INTEGER NOT NULL DEFAULT 0 CHECK (flee_hp_bp BETWEEN 0 AND 10000),
    retarget_ms      INTEGER NOT NULL DEFAULT 4000,
    retarget_rule    TEXT NOT NULL DEFAULT 'HIGHEST_THREAT' CHECK (retarget_rule IN ('NEAREST','HIGHEST_THREAT','LOWEST_HP','RANDOM')),
    stats            TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(stats)), -- armor, resistances
    sprite           TEXT NOT NULL
);

CREATE TABLE monster_abilities (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    monster_id    INTEGER NOT NULL REFERENCES monster_defs ON DELETE CASCADE,
    key           TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('MELEE','RANGED','AOE','HEAL','SUMMON','BUFF')),
    damage_stat   TEXT REFERENCES stats ON DELETE RESTRICT,
    power_min     INTEGER NOT NULL DEFAULT 0,
    power_max     INTEGER NOT NULL DEFAULT 0,
    range_tiles   INTEGER NOT NULL DEFAULT 1,
    area          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(area)), -- shape and size
    telegraph_ms  INTEGER NOT NULL DEFAULT 0 CHECK (telegraph_ms >= 0), -- warning tiles before impact
    cooldown_ms   INTEGER NOT NULL CHECK (cooldown_ms > 0),
    chance_bp     INTEGER NOT NULL DEFAULT 10000 CHECK (chance_bp BETWEEN 0 AND 10000),
    CHECK (power_min <= power_max),
    UNIQUE (monster_id, key),
    UNIQUE (monster_id, id)
);

CREATE TABLE monster_loot (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    monster_id           INTEGER NOT NULL REFERENCES monster_defs ON DELETE CASCADE,
    item_def_id          INTEGER NOT NULL REFERENCES item_defs ON DELETE RESTRICT,
    chance_ppm           INTEGER NOT NULL CHECK (chance_ppm BETWEEN 1 AND 1000000),
    quantity_min         INTEGER NOT NULL DEFAULT 1 CHECK (quantity_min > 0),
    quantity_max         INTEGER NOT NULL DEFAULT 1,
    min_contribution_bp  INTEGER NOT NULL DEFAULT 0 CHECK (min_contribution_bp BETWEEN 0 AND 10000),
    CHECK (quantity_min <= quantity_max)
);
CREATE INDEX monster_loot_monster_id_idx ON monster_loot (monster_id);

CREATE TABLE monster_spawns (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    monster_id       INTEGER NOT NULL REFERENCES monster_defs ON DELETE CASCADE,
    map_id           INTEGER NOT NULL REFERENCES maps ON DELETE CASCADE,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    radius           INTEGER NOT NULL DEFAULT 3 CHECK (radius >= 0),
    amount           INTEGER NOT NULL DEFAULT 1 CHECK (amount > 0),
    respawn_seconds  INTEGER NOT NULL CHECK (respawn_seconds > 0)
);
CREATE INDEX monster_spawns_map_id_idx ON monster_spawns (map_id);

CREATE TABLE bosses (                                       -- a boss is a monster plus this row
    monster_id           INTEGER PRIMARY KEY REFERENCES monster_defs ON DELETE CASCADE,
    map_id               INTEGER NOT NULL REFERENCES maps ON DELETE RESTRICT,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    respawn_min_seconds  INTEGER NOT NULL CHECK (respawn_min_seconds > 0),
    respawn_max_seconds  INTEGER NOT NULL,
    announce_text        TEXT,                              -- NULL = no global announcement
    next_spawn_at        TEXT,                              -- survives restarts; shown in the admin panel
    CHECK (respawn_min_seconds <= respawn_max_seconds)
);

CREATE TABLE boss_phases (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    monster_id        INTEGER NOT NULL REFERENCES bosses ON DELETE CASCADE,
    phase             INTEGER NOT NULL CHECK (phase >= 1),
    below_hp_bp       INTEGER NOT NULL CHECK (below_hp_bp BETWEEN 1 AND 10000),
    speed_multiplier_bp  INTEGER NOT NULL DEFAULT 10000 CHECK (speed_multiplier_bp > 0),
    damage_multiplier_bp INTEGER NOT NULL DEFAULT 10000 CHECK (damage_multiplier_bp > 0),
    shout             TEXT,
    UNIQUE (monster_id, phase),
    UNIQUE (monster_id, below_hp_bp),
    UNIQUE (monster_id, id)
);

CREATE TABLE boss_phase_abilities (                         -- composite FKs: only the boss's own abilities
    monster_id  INTEGER NOT NULL,
    phase_id    INTEGER NOT NULL,
    ability_id  INTEGER NOT NULL,
    PRIMARY KEY (phase_id, ability_id),
    FOREIGN KEY (monster_id, phase_id) REFERENCES boss_phases (monster_id, id) ON DELETE CASCADE,
    FOREIGN KEY (monster_id, ability_id) REFERENCES monster_abilities (monster_id, id) ON DELETE CASCADE
);

CREATE TABLE boss_kills (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    monster_id  INTEGER NOT NULL REFERENCES monster_defs ON DELETE RESTRICT,
    spawned_at  TEXT NOT NULL,
    killed_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE boss_contributions (
    boss_kill_id  INTEGER NOT NULL REFERENCES boss_kills ON DELETE CASCADE,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    damage        INTEGER NOT NULL DEFAULT 0 CHECK (damage >= 0),
    healing       INTEGER NOT NULL DEFAULT 0 CHECK (healing >= 0),
    tanked        INTEGER NOT NULL DEFAULT 0 CHECK (tanked >= 0),
    share_bp      INTEGER NOT NULL CHECK (share_bp BETWEEN 0 AND 10000),
    PRIMARY KEY (boss_kill_id, character_id)
);

-- ================================================ TRANSITIONS / DUNGEONS

CREATE TABLE map_transitions (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    kind                  TEXT NOT NULL CHECK (kind IN ('STAIRS','LADDER','ROPE','HOLE','PORTAL','DOOR')),
    from_map_id           INTEGER NOT NULL REFERENCES maps ON DELETE CASCADE,
    from_x INTEGER NOT NULL, from_y INTEGER NOT NULL, from_z INTEGER NOT NULL,
    to_map_id             INTEGER NOT NULL REFERENCES maps ON DELETE CASCADE,
    to_x INTEGER NOT NULL, to_y INTEGER NOT NULL, to_z INTEGER NOT NULL,
    required_item_def_id  INTEGER REFERENCES item_defs ON DELETE RESTRICT, -- rope, shovel, key
    consumes_item         BOOLEAN NOT NULL DEFAULT FALSE CHECK (consumes_item IN (0, 1)),
    required_level        INTEGER NOT NULL DEFAULT 1,
    UNIQUE (from_map_id, from_x, from_y, from_z)
);

CREATE TABLE dungeons (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id           INTEGER NOT NULL UNIQUE REFERENCES maps ON DELETE CASCADE,
    is_instanced     BOOLEAN NOT NULL CHECK (is_instanced IN (0, 1)),
    level_required   INTEGER NOT NULL DEFAULT 1,
    max_players      INTEGER CHECK (max_players > 0),
    time_limit_s     INTEGER CHECK (time_limit_s > 0),
    lockout_seconds  INTEGER NOT NULL DEFAULT 0 CHECK (lockout_seconds >= 0),
    key_item_def_id  INTEGER REFERENCES item_defs ON DELETE RESTRICT
);

CREATE TABLE dungeon_lockouts (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    dungeon_id    INTEGER NOT NULL REFERENCES dungeons ON DELETE CASCADE,
    locked_until  TEXT NOT NULL,
    PRIMARY KEY (character_id, dungeon_id)
);

-- ============================================================ NPCS / QUESTS

CREATE TABLE npcs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    key       TEXT NOT NULL UNIQUE,
    name      TEXT NOT NULL,
    map_id    INTEGER NOT NULL REFERENCES maps ON DELETE RESTRICT,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    dialogue  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(dialogue)), -- node graph: text, conditions, effects, choices
    sprite    TEXT NOT NULL
);

CREATE TABLE npc_shop_items (
    npc_id       INTEGER NOT NULL REFERENCES npcs ON DELETE CASCADE,
    item_def_id  INTEGER NOT NULL REFERENCES item_defs ON DELETE CASCADE,
    buy_price    INTEGER CHECK (buy_price > 0),             -- player pays
    sell_price   INTEGER CHECK (sell_price > 0),            -- player receives
    PRIMARY KEY (npc_id, item_def_id),
    CHECK (buy_price IS NOT NULL OR sell_price IS NOT NULL),
    CONSTRAINT no_npc_money_loop CHECK (sell_price <= buy_price)
);

CREATE TABLE quests (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    key                TEXT NOT NULL UNIQUE,
    name               TEXT NOT NULL,
    level_required     INTEGER NOT NULL DEFAULT 1,
    requires_quest_id  INTEGER REFERENCES quests ON DELETE RESTRICT,
    repeat_kind        TEXT NOT NULL DEFAULT 'NEVER' CHECK (repeat_kind IN ('NEVER','DAILY','WEEKLY','ALWAYS')),
    enabled            BOOLEAN NOT NULL DEFAULT TRUE CHECK (enabled IN (0, 1))
);

CREATE TABLE quest_stages (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    quest_id  INTEGER NOT NULL REFERENCES quests ON DELETE CASCADE,
    stage     INTEGER NOT NULL CHECK (stage >= 1),
    journal   TEXT NOT NULL,
    UNIQUE (quest_id, stage),
    UNIQUE (quest_id, id)
);

CREATE TABLE quest_objectives (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    stage_id     INTEGER NOT NULL REFERENCES quest_stages ON DELETE CASCADE,
    kind         TEXT NOT NULL CHECK (kind IN ('KILL','DELIVER','EXPLORE','TALK')),
    monster_id   INTEGER REFERENCES monster_defs ON DELETE RESTRICT,
    item_def_id  INTEGER REFERENCES item_defs ON DELETE RESTRICT,
    zone_id      INTEGER REFERENCES zones ON DELETE RESTRICT,
    npc_id       INTEGER REFERENCES npcs ON DELETE RESTRICT,
    required     INTEGER NOT NULL DEFAULT 1 CHECK (required > 0),
    CHECK (CASE kind WHEN 'KILL' THEN monster_id IS NOT NULL
                     WHEN 'DELIVER' THEN item_def_id IS NOT NULL AND npc_id IS NOT NULL
                     WHEN 'EXPLORE' THEN zone_id IS NOT NULL
                     ELSE npc_id IS NOT NULL END)
);

CREATE TABLE quest_rewards (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    quest_id     INTEGER NOT NULL REFERENCES quests ON DELETE CASCADE,
    item_def_id  INTEGER REFERENCES item_defs ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    xp           INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    gold         INTEGER NOT NULL DEFAULT 0 CHECK (gold >= 0)
);

CREATE TABLE character_quests (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id      INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    quest_id          INTEGER NOT NULL REFERENCES quests ON DELETE CASCADE,
    state             TEXT NOT NULL CHECK (state IN ('ACTIVE','READY_TO_CLAIM','COMPLETED')),
    current_stage_id  INTEGER NOT NULL,
    times_completed   INTEGER NOT NULL DEFAULT 0,
    available_at      TEXT,                                 -- when a daily or weekly opens again
    UNIQUE (character_id, quest_id),
    FOREIGN KEY (quest_id, current_stage_id) REFERENCES quest_stages (quest_id, id)
);

CREATE TABLE character_quest_progress (
    character_quest_id  INTEGER NOT NULL REFERENCES character_quests ON DELETE CASCADE,
    objective_id        INTEGER NOT NULL REFERENCES quest_objectives ON DELETE CASCADE,
    progress            INTEGER NOT NULL DEFAULT 0 CHECK (progress >= 0),
    PRIMARY KEY (character_quest_id, objective_id)
);

CREATE TABLE chests (                                       -- world reward chests
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id             INTEGER NOT NULL REFERENCES maps ON DELETE CASCADE,
    x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    requires_quest_id  INTEGER REFERENCES quests ON DELETE RESTRICT,
    cooldown_seconds   INTEGER CHECK (cooldown_seconds > 0), -- NULL = once per character
    UNIQUE (map_id, x, y, z)
);

CREATE TABLE chest_items (
    chest_id     INTEGER NOT NULL REFERENCES chests ON DELETE CASCADE,
    item_def_id  INTEGER NOT NULL REFERENCES item_defs ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    PRIMARY KEY (chest_id, item_def_id)
);

CREATE TABLE character_chests (
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    chest_id      INTEGER NOT NULL REFERENCES chests ON DELETE CASCADE,
    opened_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (character_id, chest_id)
);

-- ========================================================== LIVE OPERATIONS

CREATE TABLE rate_stages (                                  -- one 1+ bracket = a flat rate
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL CHECK (kind IN ('XP','SKILL','MAGIC','LOOT')),
    level_min    INTEGER NOT NULL CHECK (level_min >= 1),
    level_max    INTEGER,                                   -- NULL = no upper limit
    multiplier_bp   INTEGER NOT NULL CHECK (multiplier_bp >= 0),
    CHECK (level_max >= level_min)
);
CREATE TRIGGER rate_stages_no_overlap_insert BEFORE INSERT ON rate_stages
WHEN EXISTS (SELECT 1 FROM rate_stages r
             WHERE r.kind = NEW.kind AND r.id IS NOT NULL
               AND r.level_min <= coalesce(NEW.level_max, 9e15)
               AND NEW.level_min <= coalesce(r.level_max, 9e15))
BEGIN SELECT RAISE(ABORT, 'rate brackets overlap'); END;
CREATE TRIGGER rate_stages_no_overlap_update BEFORE UPDATE ON rate_stages
WHEN EXISTS (SELECT 1 FROM rate_stages r
             WHERE r.kind = NEW.kind AND r.id IS NOT OLD.id
               AND r.level_min <= coalesce(NEW.level_max, 9e15)
               AND NEW.level_min <= coalesce(r.level_max, 9e15))
BEGIN SELECT RAISE(ABORT, 'rate brackets overlap'); END;

CREATE TABLE rate_events (                                  -- double XP and similar; stacks on the stage rate
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('XP','SKILL','MAGIC','LOOT')),
    multiplier_bp  INTEGER NOT NULL CHECK (multiplier_bp >= 0),
    starts_at   TEXT NOT NULL,
    ends_at     TEXT NOT NULL,
    created_by  INTEGER REFERENCES accounts ON DELETE SET NULL,
    CHECK (starts_at < ends_at)
);
CREATE INDEX rate_events_ends_at_idx ON rate_events (ends_at);

CREATE TABLE ws_tickets (                                   -- single-use, ~30 s: swaps a REST login for a game socket
    token_hash    BLOB PRIMARY KEY,
    account_id    INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    character_id  INTEGER REFERENCES characters ON DELETE CASCADE, -- NULL = admin monitoring socket
    expires_at    TEXT NOT NULL,
    used_at       TEXT
);

CREATE TABLE server_commands (                              -- API/admin -> game process; the game applies and answers
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,                              -- RELOAD_RATES, KICK, EDIT_CHARACTER, BROADCAST...
    payload     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),
    status      TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPLIED','REJECTED')),
    result      TEXT CHECK (json_valid(result)),
    issued_by   INTEGER REFERENCES accounts ON DELETE SET NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    applied_at  TEXT
);
CREATE INDEX server_commands_id_idx ON server_commands (id) WHERE status = 'PENDING';

CREATE TABLE server_settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL CHECK (json_valid(value))
);

CREATE TABLE scheduled_tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL CHECK (kind IN ('SAVE','RESTART','BROADCAST','SPAWN_BOSS')),
    payload     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),
    run_at      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','DONE','FAILED','CANCELLED')),
    created_by  INTEGER REFERENCES accounts ON DELETE SET NULL
);
CREATE INDEX scheduled_tasks_run_at_idx ON scheduled_tasks (run_at) WHERE status = 'PENDING';

CREATE TABLE player_reports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id   INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    target_id     INTEGER REFERENCES characters ON DELETE CASCADE,
    body          TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','ESCALATED','CLOSED')),
    handled_by    INTEGER REFERENCES accounts ON DELETE SET NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX player_reports_created_at_idx ON player_reports (created_at) WHERE status <> 'CLOSED';

CREATE TABLE chat_messages (                                -- retention set in server_settings
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    channel       TEXT NOT NULL,
    recipient_id  INTEGER REFERENCES characters ON DELETE CASCADE,
    body          TEXT NOT NULL CHECK (length(body) <= 255),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX chat_messages_character_id_created_at_idx ON chat_messages (character_id, created_at DESC);

-- ============================================= AUDIT / ECONOMY (append-only)
-- These keep plain ids, not foreign keys, so history outlives what it describes.

CREATE TABLE audit_logs (                                   -- every staff action
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_account_id  INTEGER,                              -- NULL = the server itself
    action            TEXT NOT NULL,                        -- the permission key that was used
    target_type       TEXT,
    target_id         INTEGER,
    before            TEXT CHECK (json_valid(before)),
    after             TEXT CHECK (json_valid(after)),
    reason            TEXT,
    ip                TEXT,
    created_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX audit_logs_actor_account_id_created_at_idx ON audit_logs (actor_account_id, created_at DESC);
CREATE INDEX audit_logs_target_type_target_id_created_at_idx ON audit_logs (target_type, target_id, created_at DESC);

CREATE TABLE item_ledger (                                  -- every item create, move between owners, change, destroy
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_id       TEXT NOT NULL,                       -- groups all rows of one trade, forge, loot...
    kind               TEXT NOT NULL CHECK (kind IN ('LOOT','CRAFT','MELT','UPGRADE','REROLL','EVOLVE','GEM_INSERT','GEM_REMOVE',
                                                     'GEM_COMBINE','TRADE','DROP','PICKUP','NPC_BUY','NPC_SELL','QUEST','CHEST',
                                                     'CONSUME','STAFF','EXPIRE')),
    item_id            INTEGER NOT NULL,
    item_def_id        INTEGER NOT NULL,
    quantity_delta     INTEGER NOT NULL,                    -- 0 = moved or modified
    from_character_id  INTEGER,
    to_character_id    INTEGER,
    detail             TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(detail)), -- before/after, roll, odds, outcome
    created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX item_ledger_item_id_id_idx ON item_ledger (item_id, id);
CREATE INDEX item_ledger_operation_id_idx ON item_ledger (operation_id);

CREATE TABLE gold_ledger (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_id  TEXT NOT NULL,
    character_id  INTEGER NOT NULL,
    purse         TEXT NOT NULL CHECK (purse IN ('GOLD','BANK')),
    delta         INTEGER NOT NULL CHECK (delta <> 0),
    balance       INTEGER NOT NULL CHECK (balance >= 0),
    reason        TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX gold_ledger_character_id_id_idx ON gold_ledger (character_id, id);
CREATE INDEX gold_ledger_operation_id_idx ON gold_ledger (operation_id);

-- Old rows about hunting and shopping are added up here and then deleted, see server/apps/items/ledgers.py.
CREATE TABLE item_totals (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    day                TEXT NOT NULL,
    kind               TEXT NOT NULL,
    item_def_id        INTEGER NOT NULL,
    from_character_id  INTEGER NOT NULL,                    -- 0 = nobody
    to_character_id    INTEGER NOT NULL,
    quantity           INTEGER NOT NULL,
    times              INTEGER NOT NULL CHECK (times >= 0), -- how many rows of the ledger this was
    UNIQUE (day, kind, item_def_id, from_character_id, to_character_id)
);

CREATE TABLE gold_totals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           TEXT NOT NULL,
    character_id  INTEGER NOT NULL,
    purse         TEXT NOT NULL,
    reason        TEXT NOT NULL,
    gained        INTEGER NOT NULL CHECK (gained >= 0),
    paid          INTEGER NOT NULL CHECK (paid >= 0),
    times         INTEGER NOT NULL CHECK (times >= 0),
    UNIQUE (day, character_id, purse, reason)
);

CREATE TABLE ledger_marks (                                -- how far that has got
    ledger     TEXT PRIMARY KEY,
    last_id    INTEGER NOT NULL CHECK (last_id >= 0),
    last_item  INTEGER NOT NULL CHECK (last_item >= 0)      -- the highest item id among those rows, so that none is given twice
);

CREATE TABLE processed_operations (                         -- a retried client request can never run twice
    character_id  INTEGER NOT NULL REFERENCES characters ON DELETE CASCADE,
    request_id    TEXT NOT NULL,
    result        TEXT NOT NULL CHECK (json_valid(result)),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (character_id, request_id)
);

CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;
CREATE TRIGGER audit_logs_no_delete BEFORE DELETE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;
CREATE TRIGGER item_ledger_no_update BEFORE UPDATE ON item_ledger
BEGIN SELECT RAISE(ABORT, 'item_ledger is append-only'); END;
CREATE TRIGGER item_ledger_no_delete BEFORE DELETE ON item_ledger
WHEN OLD.kind NOT IN ('LOOT','NPC_SELL','NPC_BUY','CONSUME') OR OLD.id > coalesce((SELECT last_id FROM ledger_marks WHERE ledger = 'item_ledger'), 0)
BEGIN SELECT RAISE(ABORT, 'item_ledger is append-only'); END;
CREATE TRIGGER gold_ledger_no_update BEFORE UPDATE ON gold_ledger
BEGIN SELECT RAISE(ABORT, 'gold_ledger is append-only'); END;
CREATE TRIGGER gold_ledger_no_delete BEFORE DELETE ON gold_ledger
WHEN OLD.reason NOT IN ('LOOT','NPC_SELL','NPC_BUY') OR OLD.id > coalesce((SELECT last_id FROM ledger_marks WHERE ledger = 'gold_ledger'), 0)
BEGIN SELECT RAISE(ABORT, 'gold_ledger is append-only'); END;
