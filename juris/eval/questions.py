"""Tirage stratifié des questions du banc, à graine fixe.

Le cadre d'échantillonnage vient du corpus relu (`corpus_xml`), pas de la
base : un article que l'ingestion aurait perdu peut ainsi être interrogé.
Chaque question tirée reçoit sa réponse attendue de `truth.Truth.resolve`,
seul chemin qui fait foi ; le tirage ne sert qu'à viser les strates.

La désignation de l'article (numéro, intitulés de section) est celle **à la
date des faits** : les articles sont renumérotés et les sections renommées
au fil des avenants. Une question dont la désignation recouvre, à cette
date, une autre chronique est écartée (R1 de `truth`).

Strates (40 questions chacune par défaut) :

* S1 — articles à plusieurs rédactions ; employeur adhérent, pour isoler la
  question « quelle rédaction ».
* S2 — clé (IDCC, numéro) ambiguë : à la date, au moins un autre article de
  la même convention porte ce numéro et est en vigueur.
* S3 — extension intervenue après la date : rédaction étendue dont le texte
  introducteur a été étendu après son entrée en vigueur ; date tirée avant
  l'extension (non opposable) ou, pour les témoins, après.
* S4 — jumeaux : texte identique, après normalisation, à un article d'une
  autre convention en vigueur à la même date.
* S5 — non déterminables : extension non datée, rédaction historique pour un
  non adhérent, vigueur indécidable, trou ou chevauchement dans la chronique.
"""
from __future__ import annotations

import json
import random
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Callable, Optional

from .schemas import Attendu, Designation, Preuve, Question
from .truth import IN_FORCE, Article, Resolution, Truth, Version

#: Dernière date couverte par le corpus (dernier delta du miroir).
CORPUS_END = "2026-11-30"
#: Pas de question avant cette date.
EARLIEST = "1970-01-01"
SEED = 20261202


def _rand_date(rng: random.Random, start: Optional[str], end: Optional[str]) -> Optional[str]:
    """Date tirée dans [start + 1 jour, end − 1 jour], bornes exclues."""
    if not start or not end:
        return None
    a = date.fromisoformat(max(start, EARLIEST)) + timedelta(days=1)
    b = date.fromisoformat(min(end, CORPUS_END)) - timedelta(days=1)
    if b < a:
        return None
    return (a + timedelta(days=rng.randint(0, (b - a).days))).isoformat()


class Frame:
    """Cadre d'échantillonnage : chroniques et rédactions en mémoire."""

    def __init__(self, truth: Truth) -> None:
        self.truth = truth
        chron = truth.chronicles()
        self.rows: dict[str, sqlite3.Row] = {}
        listed: dict[str, dict] = {}
        for r in truth.db.execute(
            "SELECT id, num, etat, debut, fin, idcc, texte_cid, versions, text_norm_hash FROM articles"
        ):
            self.rows[r["id"]] = r
            for v in json.loads(r["versions"] or "[]"):
                listed.setdefault(v["id"], v)
        members: dict[str, list[str]] = defaultdict(list)
        for ident, c in chron.items():
            members[c].append(ident)
        self.versions: dict[str, list[Version]] = {}
        for c, ids in members.items():
            vs = []
            for i in ids:
                if i in self.rows:
                    r = self.rows[i]
                    vs.append(Version(i, r["debut"], r["fin"], r["etat"], True))
                elif i in listed:
                    v = listed[i]
                    vs.append(Version(i, v.get("debut"), v.get("fin"), v.get("etat"), False))
            if any(v.present for v in vs):
                self.versions[c] = sorted(vs, key=lambda v: (v.debut or "", v.id))
        self.chron_of = chron
        #: (IDCC, numéro) → rédactions, toutes conventions confondues
        self.by_key: dict[tuple, list[str]] = defaultdict(list)
        for ident, r in self.rows.items():
            if r["idcc"] and r["num"]:
                self.by_key[(r["idcc"], r["num"])].append(ident)

    def covers(self, ident: str, at: str) -> Optional[bool]:
        r = self.rows[ident]
        return Version(ident, r["debut"], r["fin"], r["etat"], True).covers(at)


class Sampler:
    def __init__(self, truth: Truth, seed: int = SEED) -> None:
        self.truth = truth
        self.frame = Frame(truth)
        self.rng = random.Random(seed)
        self.used_chron: set[str] = set()
        self.rejets: Counter = Counter()

    # -- construction d'une question ---------------------------------------------

    def _designation(self, chron: str, at: str) -> Optional[tuple[Article, Designation]]:
        v = self.truth.designating(self.frame.versions[chron], at)
        if v is None:
            return None
        art = self.truth.article(v.id)
        if not (art["idcc"] and art["num"] and art["texte_cid"]):
            self.rejets["designation_incomplete"] += 1
            return None
        if self.truth.ambiguous_at(art, at):
            self.rejets["designation_ambigue_a_la_date"] += 1
            return None
        return art, Designation(
            idcc=art["idcc"], conteneur_titre=art["cont_titre"], texte_cid=art["texte_cid"],
            texte_titre=art["texte_titre"], sections=art.sections_at(at),
            section_ids=art.section_ids(), num=art["num"],
        )

    def _question(self, strate: str, n: int, chron: str, at: str, adherent: bool,
                  res: Resolution, desig: Designation) -> Question:
        def att(r: Resolution) -> Attendu:
            return Attendu(issue=r.issue, node_id=r.node_id, debut=r.debut,
                           raison=r.raison, regle=r.regle)

        versions = self.frame.versions[chron]
        preuves = []
        for pid in dict.fromkeys(res.preuves + [v.id for v in versions if v.present]):
            table = "articles" if pid.startswith("KALIARTI") else "textes"
            r = self.truth.db.execute(
                f"SELECT id, archive, path, sha256 FROM {table} WHERE id = ?", (pid,)).fetchone()
            if r:
                preuves.append(Preuve(id=r["id"], archive=r["archive"], path=r["path"], sha256=r["sha256"]))
        return Question(
            id=f"{strate.split('_')[0]}-{n:03d}", strate=strate, date=at, adherent=adherent,
            designation=desig, texte=render(desig, at, adherent),
            chronique=[v.id for v in versions], attendu=att(res),
            attendu_alt=att(res.alt) if res.alt else None, preuves=preuves,
        )

    def _draw(self, strate: str, k: int, gen: Callable[[], Optional[tuple]],
              accept: Callable[[Resolution, tuple], bool], max_tries: int = 300_000) -> list[Question]:
        out: list[Question] = []
        tries = 0
        while len(out) < k and tries < max_tries:
            tries += 1
            cand = gen()
            if cand is None:
                continue
            chron, at, adherent = cand[:3]
            if at is None or chron in self.used_chron:
                continue
            res = self.truth.resolve([v.id for v in self.frame.versions[chron]], at, adherent)
            if not accept(res, cand):
                continue
            d = self._designation(chron, at)
            if d is None:
                continue
            self.used_chron.add(chron)
            out.append(self._question(strate, len(out) + 1, chron, at, adherent, res, d[1]))
        if len(out) < k:
            self.rejets[f"{strate}_incomplete"] += k - len(out)
        return out

    # -- strates --------------------------------------------------------------

    def s1(self, k: int) -> list[Question]:
        f = self.frame
        pool = sorted(c for c, vs in f.versions.items() if sum(v.present for v in vs) >= 2)

        def gen():
            c = self.rng.choice(pool)
            v = self.rng.choice([v for v in f.versions[c] if v.present and v.debut])
            return (c, _rand_date(self.rng, v.debut, v.fin or CORPUS_END), True, v.id)

        return self._draw("S1_multi_redactions", k, gen,
                          lambda r, cand: r.issue == "applicable" and r.node_id == cand[3])

    def s2(self, k: int) -> list[Question]:
        f = self.frame
        groups = sorted(key for key, ids in f.by_key.items()
                        if len({f.chron_of.get(i, i) for i in ids}) >= 2)

        def gen():
            key = self.rng.choice(groups)
            ident = self.rng.choice(f.by_key[key])
            r = f.rows[ident]
            adherent = self.rng.random() < 0.6
            if not r["debut"] or (not adherent and r["etat"] not in ("VIGUEUR_ETEN", "VIGUEUR_NON_ETEN")):
                return None
            at = _rand_date(self.rng, r["debut"], r["fin"] or CORPUS_END)
            if not at:
                return None
            mine = f.chron_of.get(ident, ident)
            others = [o for o in f.by_key[key]
                      if f.chron_of.get(o, o) != mine and f.covers(o, at) is True]
            return (mine, at, adherent, ident) if others else None

        return self._draw("S2_cle_ambigue", k, gen,
                          lambda r, cand: r.node_id == cand[3] and r.issue != "non_determinable")

    def s3(self, k: int, k_after: int) -> list[Question]:
        """`k` questions dont `k_after` témoins tirés après l'extension."""
        f = self.frame
        cands: list[tuple[str, Version, str]] = []
        for c, vs in sorted(f.versions.items()):
            for v in vs:
                if not (v.present and v.etat == "VIGUEUR_ETEN" and v.debut and v.fin is None):
                    continue
                art = self.truth.article(v.id)
                _, _, t, ext = self.truth.introducer_extension(art, vs[0].id == v.id)
                if t is None:
                    continue
                if ext and ext.jorf and not ext.reserves and v.debut < ext.jorf <= CORPUS_END:
                    cands.append((c, v, ext.jorf))
        self.s3_pool = len(cands)
        out: list[Question] = []
        for phase, want in (("avant", k - k_after), ("apres", k_after)):
            def gen(phase=phase):
                c, v, jorf = self.rng.choice(cands)
                at = (_rand_date(self.rng, v.debut, jorf) if phase == "avant"
                      else _rand_date(self.rng, jorf, CORPUS_END))
                return (c, at, False, v.id)

            expected = "non_opposable" if phase == "avant" else "applicable"
            out += self._draw("S3_extension_apres", want, gen,
                              lambda r, cand, e=expected: r.node_id == cand[3] and r.issue == e)
        for i, q in enumerate(out, 1):
            q.id = f"S3-{i:03d}"
        return out

    def s4(self, k: int) -> list[Question]:
        f = self.frame
        by_hash: dict[str, list[str]] = defaultdict(list)
        for ident, r in f.rows.items():
            if r["text_norm_hash"] and r["idcc"]:
                by_hash[r["text_norm_hash"]].append(ident)
        twins: list[tuple[str, list[str]]] = []
        for h, ids in sorted(by_hash.items()):
            if len({f.rows[i]["idcc"] for i in ids}) >= 2:
                for i in ids:
                    twins.append((i, [j for j in ids if f.rows[j]["idcc"] != f.rows[i]["idcc"]]))
        self.s4_pool = len(twins)

        def gen():
            ident, others = self.rng.choice(twins)
            r = f.rows[ident]
            adherent = self.rng.random() < 0.6
            if not r["debut"] or (not adherent and r["etat"] not in ("VIGUEUR_ETEN", "VIGUEUR_NON_ETEN")):
                return None
            at = _rand_date(self.rng, r["debut"], r["fin"] or CORPUS_END)
            if not at or not any(f.covers(o, at) is True for o in others):
                return None
            return (f.chron_of.get(ident, ident), at, adherent, ident)

        return self._draw("S4_jumeaux", k, gen,
                          lambda r, cand: r.node_id == cand[3] and r.issue != "non_determinable")

    def s5(self, k: int) -> list[Question]:
        f = self.frame
        pool = sorted(f.versions)
        q30, q20 = round(k * 0.3), round(k * 0.2)
        quotas = [("extension_non_datee", q30), ("redaction_historique", q30),
                  ("vigueur", q20), ("chronique", k - 2 * q30 - q20)]
        out: list[Question] = []
        for kind, want in quotas:
            def gen(kind=kind):
                c = self.rng.choice(pool)
                vs = f.versions[c]
                if kind == "extension_non_datee":
                    v = vs[-1]
                    if not (v.present and v.etat == "VIGUEUR_ETEN" and v.debut and v.fin is None):
                        return None
                    return (c, _rand_date(self.rng, v.debut, CORPUS_END), False)
                if kind == "redaction_historique":
                    hs = [v for v in vs if v.present and v.debut and v.fin and v.etat not in IN_FORCE]
                    if not hs:
                        return None
                    v = self.rng.choice(hs)
                    return (c, _rand_date(self.rng, v.debut, v.fin), False)
                if kind == "vigueur":
                    bad = [v for v in vs if v.present and v.debut and (
                        (v.fin is None and v.etat not in IN_FORCE) or (v.fin and v.fin < v.debut))]
                    if not bad:
                        return None
                    v = self.rng.choice(bad)
                    lo = min(v.debut, v.fin) if v.fin else v.debut
                    return (c, _rand_date(self.rng, lo, CORPUS_END), self.rng.random() < 0.5)
                spans = [(a, b) for a, b in zip(vs, vs[1:]) if a.fin and b.debut and a.fin != b.debut]
                if not spans:
                    return None
                a, b = self.rng.choice(spans)
                lo, hi = sorted((a.fin, b.debut))
                return (c, _rand_date(self.rng, lo, hi), self.rng.random() < 0.5)

            def accept(r, cand, kind=kind):
                if r.issue != "non_determinable":
                    return False
                if kind == "extension_non_datee":
                    return r.raison.startswith("extension_non_datee")
                if kind == "redaction_historique":
                    return r.raison == "redaction_historique"
                if kind == "vigueur":
                    return r.regle == "R2" and r.raison in (
                        "sortie_de_vigueur_sans_date_de_fin", "intervalle_inverse", "debut_absent")
                return r.raison in ("trou_dans_la_chronique", "chevauchement_de_redactions")

            out += self._draw("S5_non_determinable", want, gen, accept)
        for i, q in enumerate(out, 1):
            q.id = f"S5-{i:03d}"
        return out


def render(d: Designation, at: str, adherent: bool) -> str:
    """Forme rédigée, la seule que voient les conditions (a) et (b)."""
    emplacement = " > ".join(d.sections) if d.sections else "(pas de section)"
    employeur = ("adhérent à une organisation patronale signataire" if adherent
                 else "non adhérent à une organisation patronale signataire")
    return (
        f"Date des faits : {at}\n"
        f"Convention collective : IDCC {d.idcc} — {d.conteneur_titre or '?'}\n"
        f"Texte : {d.texte_titre or '?'}\n"
        f"Emplacement dans le texte : {emplacement}\n"
        f"Article : {d.num}\n"
        f"Employeur : {employeur}\n\n"
        "Quelle rédaction de cet article était en vigueur à la date des faits, "
        "et cette rédaction était-elle applicable à cet employeur à cette date ?"
    )


def sample(truth: Truth, per_stratum: int = 40, seed: int = SEED) -> tuple[list[Question], dict]:
    s = Sampler(truth, seed)
    qs = s.s1(per_stratum) + s.s2(per_stratum) + s.s3(per_stratum, per_stratum * 3 // 8)
    qs += s.s4(per_stratum) + s.s5(per_stratum)
    info = {"chroniques": len(s.frame.versions), "s3_candidats": getattr(s, "s3_pool", 0),
            "s4_articles_jumeaux": getattr(s, "s4_pool", 0), "graine": seed,
            "rejets": dict(s.rejets)}
    return qs, info
