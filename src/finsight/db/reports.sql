-- The report text (task 4.2, D056): which reports we have, cut into pieces.
-- Kept apart from schema.sql on purpose: loading a company's numbers again, or
-- rebuilding the number tables, must not delete its report.

CREATE TABLE IF NOT EXISTS reports (
    accn        text PRIMARY KEY,              -- the SEC's report number
    cik         bigint NOT NULL,               -- same as companies.cik; no foreign key, see above
    form        text NOT NULL,                 -- 10-K
    fiscal_year integer NOT NULL,              -- as the company says on the cover
    period_end  date NOT NULL,                 -- "2024" ends on different dates per company
    url         text NOT NULL,
    sha256      text NOT NULL,                 -- checksum of the file it was cut from
    loaded_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS report_pieces (
    accn      text NOT NULL REFERENCES reports ON DELETE CASCADE,
    piece     integer NOT NULL,                -- 1, 2, 3 in reading order: 41 is followed by 42
    item      text,                            -- '7' for Item 7; empty on the cover page
    headings  text[] NOT NULL,                 -- from the item down to the nearest heading
    page      text NOT NULL,                   -- as printed in the report; '' if none
    url       text NOT NULL,                   -- opens the report near this piece
    words     integer NOT NULL,
    has_table boolean NOT NULL,
    content   text NOT NULL,                   -- one paragraph or table row per line
    PRIMARY KEY (accn, piece)
);

CREATE TABLE IF NOT EXISTS report_vectors (    -- each piece's meaning as a list of numbers (D058)
    accn   text NOT NULL,
    piece  integer NOT NULL,
    model  text NOT NULL,                      -- vectors of different models cannot be compared
    vector real[] NOT NULL,                    -- length 1, so a product of two gives their closeness
    PRIMARY KEY (accn, piece, model),
    FOREIGN KEY (accn, piece) REFERENCES report_pieces ON DELETE CASCADE
);
