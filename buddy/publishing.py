"""BuddyForge Publishing Studio: private, owner-controlled magazine workspace.

V1 intentionally has no public publishing, store listing, payment, or outbound
distribution routes. It exposes a read-only first-project dossier and workflow
blueprint for review before any owner-authorized release.
"""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from .main import require_owner_token
from fastapi import Depends
from pathlib import Path

router = APIRouter()
STUDIO_PATH = Path(__file__).with_name("publishing_studio.html")


@router.get("/publishing", response_class=HTMLResponse)
def publishing_studio() -> HTMLResponse:
    return HTMLResponse(
        STUDIO_PATH.read_text(encoding="utf-8"),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": (
                "default-src 'self'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'; "
                "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
            ),
        },
    )


@router.get("/api/publishing/first-project")
def first_project(_: None = Depends(require_owner_token)) -> dict:
    """Return the owner-supplied Hoodfellaz NC launch dossier; never publish it."""
    return {
        "id": "hfnc-issue-001",
        "company": "BuddyForge Publishing & Media",
        "series": "Northern Cape Sound Archive",
        "issue": 1,
        "working_title": "Hoodfellaz NC: Die Sound Vannie Ghetto",
        "status": "private_draft",
        "publication_locked": True,
        "owner_release_command_required": True,
        "source_basis": "Facts and release details supplied by the owner in this conversation; independent fact-checking remains outstanding.",
        "editorial": {
            "dek": "From Kimberley roots to Warrenvale's street-rap identity, a first-edition profile of a Northern Cape collective and the artists carrying its sound forward.",
            "article": (
                "In the story supplied for this first edition, Hoodfellaz NC begins in Kimberley in 2006, "
                "founded by Talksick and producer JB Da Baller. The account places a key chapter in Warrenvale "
                "in 2008, after JB Da Baller relocated to the community and the crew's circle widened to include "
                "local voices such as Yung-Pedro, Marquez Da X Factor and Murd'D. The dossier also records a "
                "2010 FIFA World Cup fan-park performance. Those dates, credits and performance details are "
                "editorial leads to verify with the artists and primary records before release.\n\n"
                "The collective's banner, #DieSoundVannieGhetto, frames the music as a record of place: "
                "Afrikaans bars, local experience and the daily work of making a way forward. The supplied "
                "brief describes a sound that moves between raw lyricism, boom-bap foundations and newer trap "
                "production. Rather than flattening that history into nostalgia, this issue treats Warrenvale "
                "as an active creative centre whose artists continue to document their own streets.\n\n"
                "The current chapter gives particular attention to Waydy, also recording as WayDer, described "
                "in the supplied material as a vocalist and beatmaker within Hoodfellaz NC. His listed solo "
                "and self-produced titles include 'Corruption', 'Ek Is Lief Vir Mamma' and 'Halloween' featuring "
                "Mike R3ps. The crew collaboration 'Ons Moet Hustle' and Glen Jones's 'Wat Kan Hulle Maak' "
                "featuring WayDer and Benjamen YTTG provide further listening leads. Release dates, exact "
                "credits and production metadata must be checked against original uploads and artist approval.\n\n"
                "The visual chapter belongs to HF FILMZ NC. The supplied credits name Glen Jones, Wendell "
                "Eksteen and Nishaan John Eksteen in connection with videos shot in Warrenvale, including "
                "'Straatligte & Rookwolke', 'Vuurwarm' and 'Ons Moet Hustle'. The edition will use only "
                "photographs and video stills cleared by their owners; no generated likenesses will stand in "
                "for real artists.\n\n"
                "Rickeano, also credited as Rickeanu, is introduced as an independent artist in the wider "
                "Afrikaans rap underground. The supplied brief points to a guest appearance on Johnwill "
                "Kingsley's 'Os is hie om te Pay', produced by Beat.by.Deekzy. This issue keeps the distinction "
                "clear: shared regional context is not proof of an unreleased collaboration. Any Waydy–Rickeano "
                "joint work will be covered only if an identifiable track, recording or direct confirmation "
                "is provided.\n\n"
                "This opening edition is therefore both a celebration and a working archive: names, songs, "
                "places, visuals and community channels gathered into a record that the artists can correct, "
                "extend and own. Its final pages will be completed with first-hand interviews, approved images, "
                "verified credits and the voices of the people who built the scene."
            ),
            "fact_check_items": [
                "Confirm the 2006 founding account and original member credits with Talksick and JB Da Baller.",
                "Verify the 2008 Warrenvale move and member history.",
                "Confirm the 2010 FIFA World Cup fan-park performance and event name.",
                "Verify each track title, release date, performer and producer against primary uploads.",
                "Confirm HF FILMZ NC credits and obtain written image/video permissions.",
                "Request Waydy/WayDer and Rickeano/Rickeanu artist biographies and direct quotes.",
                "Do not imply a Waydy–Rickeano collaboration without a verifiable recording or confirmation."
            ],
        },
        "production": {
            "format": ["responsive web edition", "downloadable PDF", "print-ready PDF"],
            "photo_policy": "Use real, rights-cleared artist and location photographs only. No AI-generated substitute likenesses.",
            "assets_missing": ["approved Hoodfellaz NC group photo", "Waydy/WayDer portrait", "Rickeano/Rickeanu portrait", "HF FILMZ NC stills", "artist-approved logos"],
        },
        "workflow": [
            {"stage": "Planning & commissioning", "owner": "Editor-in-chief + research desk", "state": "draft"},
            {"stage": "Research & fact checking", "owner": "Research desk", "state": "needs_review"},
            {"stage": "Artist interviews & permissions", "owner": "Talent relations", "state": "blocked_on_artist_input"},
            {"stage": "Writing & copy edit", "owner": "Editorial desk", "state": "draft"},
            {"stage": "Art direction & layout", "owner": "Creative studio", "state": "planned"},
            {"stage": "PDF/web production & QA", "owner": "Production desk", "state": "planned"},
            {"stage": "Owner release approval", "owner": "Owner", "state": "locked"},
            {"stage": "Store listing, sales & distribution", "owner": "Commerce desk", "state": "disabled_until_owner_command"}
        ],
        "business_model": {
            "revenue_streams": ["single-issue digital sales", "print-on-demand editions", "subscriptions", "sponsored placements", "advertorial packages", "artist media services"],
            "commercial_controls": ["owner-approved pricing", "written advertising disclosure", "artist/image licensing", "customer consent and privacy", "refund and delivery policy", "sales and royalty ledger"],
            "integrations": "No store, payment processor, email sender or social account is connected in this build."
        }
    }
