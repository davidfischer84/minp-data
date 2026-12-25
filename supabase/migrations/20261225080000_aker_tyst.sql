-- Bortvalda platser för påminnelsen ”Glöm inte avsluta parkeringen” (funktionen 'aker').
-- Bara hashar sparas: who = hash av den personliga koden, ruta = hash av kod + kartruta (ca 65 m).
-- Utan koden går platsen inte att läsa ut. Bara funktionen läser och skriver här.
create table if not exists private.aker_tyst (
  who text not null,
  ruta text not null,
  primary key (who, ruta)
);
revoke all on private.aker_tyst from public, anon, authenticated;
