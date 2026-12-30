# engine-reapi

The reAPI engine for the host app's Video, Draft Video and Final Video Generators: every video model on
[reAPI](https://reapi.ai) (`https://reapi.ai/api/v1`, Bearer key in `REAPI_API_KEY`).

One TOML per model under `engine_reapi/endpoints/VID-Models/`. `python scripts/refresh_models.py` rewrites them from
reAPI's `llms.txt` pages (`--pages <folder>` reads saved ones); the Seedance 2.5 and MAGI-2.5 entries are made by hand.

Seedance 2.5: Face and PR can make a 480p draft (valid seven days) that a final
at 1080p finishes; Economy cannot. Reference: https://reapi.ai/docs/seedance-2-5.md.
MAGI-2.5 is one entry; the engine sends reAPI's text, image or reference model id by what the file carries
(a start picture together with references is refused). Reference: https://reapi.ai/docs/magi-2-5.md.
