from __future__ import annotations

from pathlib import Path
from typing import Optional

import requests
from PIL import Image, ImageDraw

from .models import PipelineConfig


class MediaFetcher:
    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self._seen_asset_ids: set[str] = set()
        self.last_fetch_meta: dict = {}

    def fetch_best_image(
        self, query: str, assets_dir: Path, index: int, enforce_unique: bool = True
    ) -> Optional[Path]:
        assets_dir.mkdir(parents=True, exist_ok=True)
        self.last_fetch_meta = {
            "scene_index": index,
            "query": query,
            "source": "unknown",
            "status": "started",
            "reason": "",
        }

        movie_title = self._extract_movie_title_from_query(query)
        img = self._tmdb_poster_image(movie_title, enforce_unique=enforce_unique)
        if img is not None:
            self.last_fetch_meta.update({"source": "tmdb", "status": "ok"})
        if img is None:
            img = self._tmdb_poster_image(query, enforce_unique=enforce_unique)
            if img is not None:
                self.last_fetch_meta.update({"source": "tmdb", "status": "ok"})
        if img is None:
            img, role = self._tmdb_people_image(movie_title, enforce_unique=enforce_unique)
            if img is not None:
                self.last_fetch_meta.update({"source": "tmdb_person", "status": "ok", "reason": role})
        if img is None:
            img, role = self._tmdb_people_image(query, enforce_unique=enforce_unique)
            if img is not None:
                self.last_fetch_meta.update({"source": "tmdb_person", "status": "ok", "reason": role})

        query_candidates = [query, f"{query} official poster", f"{query} movie still"]
        if img is None:
            for candidate in query_candidates:
                img = self._pixabay_image(candidate, enforce_unique=enforce_unique)
                if img is not None:
                    self.last_fetch_meta.update({"source": "pixabay", "status": "ok"})
                    break

                img = self._pexels_image(candidate, enforce_unique=enforce_unique)
                if img is not None:
                    self.last_fetch_meta.update({"source": "pexels", "status": "ok"})
                    break

        out = assets_dir / f"scene_{index:02d}.jpg"
        if img is None:
            reusable = sorted(assets_dir.glob("scene_*.jpg"))
            if reusable:
                chosen = reusable[index % len(reusable)]
                out.write_bytes(chosen.read_bytes())
                self.last_fetch_meta.update(
                    {
                        "source": "reuse",
                        "status": "fallback",
                        "reason": f"reused_asset:{chosen.name}",
                    }
                )
                return out

            if not any([self.config.tmdb_api_key, self.config.pixabay_api_key, self.config.pexels_api_key]):
                self.last_fetch_meta.update(
                    {"source": "placeholder", "status": "fallback", "reason": "no_api_keys_configured"}
                )
            else:
                self.last_fetch_meta.update(
                    {"source": "placeholder", "status": "fallback", "reason": "no_matching_assets_found"}
                )
            self._placeholder(query, out)
            return out

        out.write_bytes(img)
        return out

    def _extract_movie_title_from_query(self, query: str) -> str:
        lower = query.lower()
        marker = " movie poster"
        idx = lower.find(marker)
        if idx <= 0:
            return ""
        return query[:idx].strip()

    def _tmdb_poster_image(self, movie_title: str, enforce_unique: bool) -> Optional[bytes]:
        if not self.config.tmdb_api_key or not movie_title:
            return None

        try:
            resp = requests.get(
                "https://api.themoviedb.org/3/search/movie",
                params={
                    "api_key": self.config.tmdb_api_key,
                    "query": movie_title,
                    "include_adult": "false",
                },
                timeout=15,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if not results:
                return None

            for movie in results:
                movie_id = movie.get("id")
                if not movie_id:
                    continue

                primary_poster = movie.get("poster_path")
                if primary_poster:
                    primary_asset_id = f"tmdb:{movie_id}:{primary_poster}"
                    if not (enforce_unique and primary_asset_id in self._seen_asset_ids):
                        primary_url = f"https://image.tmdb.org/t/p/original{primary_poster}"
                        img_resp = requests.get(primary_url, timeout=20)
                        img_resp.raise_for_status()
                        self._seen_asset_ids.add(primary_asset_id)
                        return img_resp.content

                images_resp = requests.get(
                    f"https://api.themoviedb.org/3/movie/{movie_id}/images",
                    params={
                        "api_key": self.config.tmdb_api_key,
                        "include_image_language": "en,te,null",
                    },
                    timeout=15,
                )
                images_resp.raise_for_status()
                images_data = images_resp.json()
                posters = images_data.get("posters", [])
                backdrops = images_data.get("backdrops", [])

                for image_item in posters + backdrops:
                    file_path = image_item.get("file_path")
                    if not file_path:
                        continue
                    asset_id = f"tmdb:{movie_id}:{file_path}"
                    if enforce_unique and asset_id in self._seen_asset_ids:
                        continue

                    url = f"https://image.tmdb.org/t/p/original{file_path}"
                    img_resp = requests.get(url, timeout=20)
                    img_resp.raise_for_status()
                    self._seen_asset_ids.add(asset_id)
                    return img_resp.content
        except Exception:
            return None
        return None

    def _tmdb_people_image(self, movie_title: str, enforce_unique: bool) -> tuple[Optional[bytes], str]:
        if not self.config.tmdb_api_key or not movie_title:
            return None, ""

        try:
            resp = requests.get(
                "https://api.themoviedb.org/3/search/movie",
                params={
                    "api_key": self.config.tmdb_api_key,
                    "query": movie_title,
                    "include_adult": "false",
                },
                timeout=15,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if not results:
                return None, ""

            for movie in results:
                movie_id = movie.get("id")
                if not movie_id:
                    continue
                credits_resp = requests.get(
                    f"https://api.themoviedb.org/3/movie/{movie_id}/credits",
                    params={"api_key": self.config.tmdb_api_key},
                    timeout=15,
                )
                credits_resp.raise_for_status()
                credits = credits_resp.json()
                crew = credits.get("crew", [])
                cast = credits.get("cast", [])

                director = next((c for c in crew if c.get("job") == "Director"), None)
                lead_cast = [c for c in cast if c.get("order", 999) <= 3]
                candidates = []
                if director:
                    candidates.append(("director", director))
                candidates.extend(("hero", c) for c in lead_cast)

                for role, person in candidates:
                    profile_path = person.get("profile_path")
                    person_id = person.get("id")
                    if not profile_path or not person_id:
                        continue
                    asset_id = f"tmdb_person:{person_id}:{profile_path}"
                    if enforce_unique and asset_id in self._seen_asset_ids:
                        continue
                    url = f"https://image.tmdb.org/t/p/original{profile_path}"
                    img_resp = requests.get(url, timeout=20)
                    img_resp.raise_for_status()
                    self._seen_asset_ids.add(asset_id)
                    return img_resp.content, role
        except Exception:
            return None, ""
        return None, ""

    def _pixabay_image(self, query: str, enforce_unique: bool) -> Optional[bytes]:
        if not self.config.pixabay_api_key:
            return None
        try:
            resp = requests.get(
                "https://pixabay.com/api/",
                params={
                    "key": self.config.pixabay_api_key,
                    "q": query,
                    "image_type": "photo",
                    "orientation": "vertical",
                    "safesearch": "true",
                    "per_page": 10,
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("hits", [])
            if not hits:
                return None

            for hit in hits:
                if self._is_suspected_watermarked(
                    " ".join(
                        [
                            str(hit.get("tags", "")),
                            str(hit.get("user", "")),
                            str(hit.get("pageURL", "")),
                        ]
                    )
                ):
                    continue

                asset_id = f"pixabay:{hit.get('id')}"
                if enforce_unique and asset_id in self._seen_asset_ids:
                    continue

                url = hit.get("largeImageURL") or hit.get("webformatURL")
                if not url:
                    continue
                img_resp = requests.get(url, timeout=20)
                img_resp.raise_for_status()
                self._seen_asset_ids.add(asset_id)
                return img_resp.content
        except Exception:
            return None
        return None

    def _pexels_image(self, query: str, enforce_unique: bool) -> Optional[bytes]:
        if not self.config.pexels_api_key:
            return None
        try:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "orientation": "portrait", "per_page": 10},
                headers={"Authorization": self.config.pexels_api_key},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            photos = data.get("photos", [])
            if not photos:
                return None

            for photo in photos:
                if self._is_suspected_watermarked(
                    " ".join(
                        [
                            str(photo.get("alt", "")),
                            str(photo.get("url", "")),
                            str(photo.get("photographer", "")),
                        ]
                    )
                ):
                    continue

                asset_id = f"pexels:{photo.get('id')}"
                if enforce_unique and asset_id in self._seen_asset_ids:
                    continue

                src = photo.get("src", {})
                url = src.get("large2x") or src.get("large") or src.get("original")
                if not url:
                    continue
                img_resp = requests.get(url, timeout=20)
                img_resp.raise_for_status()
                self._seen_asset_ids.add(asset_id)
                return img_resp.content
        except Exception:
            return None
        return None

    def _is_suspected_watermarked(self, text: str) -> bool:
        marker_text = text.lower()
        markers = [
            "watermark",
            "shutterstock",
            "getty",
            "istock",
            "adobe stock",
            "dreamstime",
            "alamy",
            "depositphotos",
        ]
        return any(marker in marker_text for marker in markers)

    def _placeholder(self, query: str, out: Path) -> None:
        img = Image.new("RGB", (1080, 1920), color=(18, 20, 28))
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 1080, 420), fill=(28, 32, 46))
        draw.rectangle((0, 420, 1080, 980), fill=(22, 24, 34))
        draw.rectangle((0, 980, 1080, 1920), fill=(16, 18, 26))
        img.save(out, format="JPEG", quality=92)
