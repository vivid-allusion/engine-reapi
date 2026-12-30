# engine-reapi

The reAPI engine for the host app's Video, Draft Video and Final Video Generators: ByteDance Seedance 2.5 and MAGI-2.5 through
[reAPI](https://reapi.ai) (`https://reapi.ai/api/v1`, Bearer key in `REAPI_API_KEY`).

Four models, one TOML each under `engine_reapi/endpoints/VID-Models/`: `doubao-seedance-2.5-face`,
`doubao-seedance-2.5-eco` `seedance-2.5-pr` and `magi-2-5`. Face and PR can make a 480p draft (valid seven days) that a final
at 1080p finishes; Economy cannot. Reference: https://reapi.ai/docs/seedance-2-5.md.
MAGI-2.5 is one entry; the engine sends reAPI's text, image or reference model id by what the file carries
(a start picture together with references is refused). Reference: https://reapi.ai/docs/magi-2-5.md.
