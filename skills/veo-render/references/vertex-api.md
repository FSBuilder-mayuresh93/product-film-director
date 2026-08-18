# Vertex AI Veo — the raw surface

What `veo_client.py` is doing underneath, for when you need to debug it or reach a
parameter the client does not expose.

## Endpoints

Submit — returns a long-running operation name, not a video:

```
POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}
     /locations/{LOCATION}/publishers/google/models/{MODEL}:predictLongRunning
Authorization: Bearer {token}
Content-Type: application/json
```

Poll — note this is a POST with the operation name in the body, not a GET:

```
POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}
     /locations/{LOCATION}/publishers/google/models/{MODEL}:fetchPredictOperation
{"operationName": "projects/.../operations/..."}
```

Poll every ~10s. Generation is typically 1–3 minutes for an 8s clip; give it 15
before declaring failure. The response has `"done": true` when finished, and either
`response.videos[]` or an `error`.

## Request body

```json
{
  "instances": [{
    "prompt": "A lone engineer at a standing desk ...",
    "image":     {"bytesBase64Encoded": "...", "mimeType": "image/png"},
    "lastFrame": {"gcsUri": "gs://bucket/end.png", "mimeType": "image/png"},
    "referenceImages": [
      {"image": {"bytesBase64Encoded": "..."}, "referenceType": "style"}
    ],
    "video": {"gcsUri": "gs://bucket/prev.mp4", "mimeType": "video/mp4"}
  }],
  "parameters": {
    "sampleCount": 1,
    "durationSeconds": 8,
    "aspectRatio": "16:9",
    "resolution": "1080p",
    "personGeneration": "allow_adult",
    "generateAudio": false,
    "negativePrompt": "text, logos, watermark",
    "seed": 1234,
    "storageUri": "gs://bucket/out/",
    "enhancePrompt": true
  }
}
```

`instances` always has exactly one element. Images are either inlined base64 or a
`gcsUri`; inline has a **20 MB** ceiling.

## Parameters that matter

| field | values | notes |
|---|---|---|
| `durationSeconds` | 4, 6, 8 | not arbitrary. Generate 8 and trim |
| `aspectRatio` | `16:9`, `9:16` | no 1:1, no 4:5 — pad in the edit |
| `resolution` | `720p`, `1080p`, `4k` | 4k costs the same per second but takes longer |
| `sampleCount` | 1–4 | **each sample bills as a full generation** |
| `seed` | int | reproducible with an identical request |
| `personGeneration` | `allow_adult`, `dont_allow` | regional restrictions apply |
| `generateAudio` | bool | **leave false** — the film has a scripted VO |
| `enhancePrompt` | bool | model rewrites your prompt. Off for controlled looks |
| `storageUri` | `gs://…/` | write to GCS instead of returning bytes. Use for 4k |
| `negativePrompt` | string | what must not appear |

Output is 24 fps regardless of what the rest of your film runs at — the assembler
conforms it, which is why mixed-source films do not stutter.

## Continuity inputs

- **`image`** — first frame. Image-to-video.
- **`lastFrame`** — with `image`, interpolates between the two.
- **`referenceImages`** — up to **3**, each `referenceType` of `"style"` or
  `"asset"`. Style transfers look; asset transfers a specific subject.
- **`video`** — extend an existing clip. The source usually needs to be in GCS.

## Response

```json
{"done": true, "response": {"videos": [
  {"bytesBase64Encoded": "...", "mimeType": "video/mp4"}
]}}
```

or, with `storageUri` set:

```json
{"done": true, "response": {"videos": [{"gcsUri": "gs://bucket/out/0.mp4"}]}}
```

Safety filtering shows up as `raiMediaFilteredReasons` with a count of how many
samples were dropped. Fewer videos than `sampleCount` and no error means filtering.

## Models

| id | notes |
|---|---|
| `veo-3.1-generate-001` | current standard |
| `veo-3.1-fast-generate-001` | ~4× cheaper, noticeably faster, very usable |
| `veo-3.1-lite-generate-001` | preview; tighter quota |
| `veo-3.0-generate-001` | fallback |
| `veo-3.0-fast-generate-001` | fallback |
| `veo-2.0-generate-001` | older; still fine for abstract motion |

Availability varies by region. A 404 on the model name is nearly always a region
problem — try `us-central1` first.

## Debugging with curl

```bash
TOKEN=$(gcloud auth print-access-token)
PROJECT=my-project
LOC=us-central1
MODEL=veo-3.1-fast-generate-001

OP=$(curl -s -X POST \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "https://$LOC-aiplatform.googleapis.com/v1/projects/$PROJECT/locations/$LOC/publishers/google/models/$MODEL:predictLongRunning" \
  -d '{"instances":[{"prompt":"A slow dolly through an empty datacentre aisle, cold blue light, 35mm"}],
       "parameters":{"durationSeconds":4,"aspectRatio":"16:9","resolution":"720p","generateAudio":false}}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["name"])')

curl -s -X POST \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "https://$LOC-aiplatform.googleapis.com/v1/projects/$PROJECT/locations/$LOC/publishers/google/models/$MODEL:fetchPredictOperation" \
  -d "{\"operationName\":\"$OP\"}" | head -c 400
```

A 4s 720p Fast clip is about $0.60 — the right size for a smoke test.

## Error reference

| status / field | meaning | fix |
|---|---|---|
| 401 | token expired | re-export `GOOGLE_ACCESS_TOKEN` |
| 403 | API off, or missing role | enable Vertex AI; grant `roles/aiplatform.user` |
| 404 | model not in this region | try `us-central1`, then a `veo-3.0` model |
| 429 | rate limit | lower `--max-parallel`; the client backs off |
| 400 `durationSeconds` | not 4/6/8 | the client's `gen_seconds()` normally prevents this |
| `raiMediaFilteredReasons` | safety filter | abstract the subject; drop named people and brands |
| done, but no `videos` | all samples filtered | as above |

## The API moves

Model ids, rates and parameters change. When something in this file contradicts an
error message from the API, the API is right. Check the current model list with:

```bash
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://us-central1-aiplatform.googleapis.com/v1/publishers/google/models" \
  | grep -o 'veo[^"]*' | sort -u
```
