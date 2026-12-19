# engine-reapi

The reAPI engine for the host app's Video, Draft Video and Final Video Generators: ByteDance Seedance 2.5 through
[reAPI](https://reapi.ai) (`https://reapi.ai/api/v1`, Bearer key in `REAPI_API_KEY`).

Three models, one TOML each under `engine_reapi/endpoints/VID-Models/`: `doubao-seedance-2.5-face`,
`doubao-seedance-2.5-eco` and `seedance-2.5-pr`. Face and PR can make a 480p draft (valid seven days) that a final
at 1080p finishes; Economy cannot. Reference: https://reapi.ai/docs/seedance-2-5.md.
