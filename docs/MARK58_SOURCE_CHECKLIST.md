# Mark LVIII source checklist

Reference: [FatihMakes/Mark-LVIII at 87ae1c6](https://github.com/FatihMakes/Mark-LVIII/tree/87ae1c6c50acbbee19020fe646b0f04512a70635).
One row per tracked reference file, in Git order. This is a byte-level inventory
and a component map, not a claim that every file has been rewritten or that the
feature is present. Python declarations are counted with the AST without running
any reference code. No reference contents, models, or config values are copied.

The working feature-by-feature evidence and gaps are in [the parity matrix](MARK58_PARITY_MATRIX.md).

| # | Reference file | Identification | M-CORE area |
|---|---|---|---|
| 1 | `.gitignore` | 2151 bytes; `be73488c715c` | Project documentation / licensing / setup |
| 2 | `AGENTS.md` | 5198 bytes; `7901f925b150` | Project documentation / licensing / setup |
| 3 | `LICENSE` | 20098 bytes; `8cfa5ae94344` | Project documentation / licensing / setup |
| 4 | `actions/background_monitor.py` | 5390 bytes; `8adc6a6f0889`; 9 Python declarations | Scoped tool broker / workflow routes |
| 5 | `actions/background_tasks.py` | 8417 bytes; `310b7b7ac2e1`; 4 Python declarations | Scoped tool broker / workflow routes |
| 6 | `actions/browser_control.py` | 62587 bytes; `e4fefe12b0a4`; 57 Python declarations | Scoped tool broker / workflow routes |
| 7 | `actions/code_helper.py` | 21380 bytes; `b56ca59b8342`; 25 Python declarations | Scoped tool broker / workflow routes |
| 8 | `actions/computer_control.py` | 29133 bytes; `8ba1e269978c`; 27 Python declarations | Scoped tool broker / workflow routes |
| 9 | `actions/computer_settings.py` | 61617 bytes; `c1af9d3025ec`; 85 Python declarations | Scoped tool broker / workflow routes |
| 10 | `actions/desktop.py` | 36164 bytes; `43523f6b66b1`; 23 Python declarations | Scoped tool broker / workflow routes |
| 11 | `actions/dev_agent.py` | 68938 bytes; `30c80e17cfaa`; 54 Python declarations | Scoped tool broker / workflow routes |
| 12 | `actions/file_controller.py` | 28200 bytes; `e5219b4b4887`; 34 Python declarations | Scoped tool broker / workflow routes |
| 13 | `actions/file_processor.py` | 40515 bytes; `519d1271df80`; 22 Python declarations | Scoped tool broker / workflow routes |
| 14 | `actions/flight_finder.py` | 13223 bytes; `35ae0641b750`; 10 Python declarations | Scoped tool broker / workflow routes |
| 15 | `actions/game_updater.py` | 43825 bytes; `485f7c587ca5`; 39 Python declarations | Scoped tool broker / workflow routes |
| 16 | `actions/open_app.py` | 26504 bytes; `2f7b4b9491e1`; 12 Python declarations | Scoped tool broker / workflow routes |
| 17 | `actions/proactive.py` | 5359 bytes; `53ec72aca553`; 5 Python declarations | Scoped tool broker / workflow routes |
| 18 | `actions/reminder.py` | 13936 bytes; `89402297f3a9`; 11 Python declarations | Scoped tool broker / workflow routes |
| 19 | `actions/routines.py` | 8336 bytes; `bee96cdc2fcd`; 3 Python declarations | Scoped tool broker / workflow routes |
| 20 | `actions/screen_processor.py` | 5429 bytes; `80dedb16a1c3`; 11 Python declarations | Scoped tool broker / workflow routes |
| 21 | `actions/send_message.py` | 16558 bytes; `260bbb84ad15`; 19 Python declarations | Scoped tool broker / workflow routes |
| 22 | `actions/system_monitor.py` | 6543 bytes; `add566373ddb`; 10 Python declarations | Scoped tool broker / workflow routes |
| 23 | `actions/video_player.py` | 27671 bytes; `46e25f010c81`; 18 Python declarations | Scoped tool broker / workflow routes |
| 24 | `actions/weather_report.py` | 6798 bytes; `bc313242b8bb`; 7 Python declarations | Scoped tool broker / workflow routes |
| 25 | `actions/web_search.py` | 17856 bytes; `1d65fbe804d8`; 26 Python declarations | Scoped tool broker / workflow routes |
| 26 | `actions/window_control.py` | 23731 bytes; `cb55cc40900f`; 18 Python declarations | Scoped tool broker / workflow routes |
| 27 | `actions/youtube_video.py` | 14820 bytes; `809ad59db828`; 17 Python declarations | Scoped tool broker / workflow routes |
| 28 | `agents/general.md` | 861 bytes; `4e6032566b1b` | Typed specialists / mission planning |
| 29 | `agents/researcher.md` | 1045 bytes; `ba3716abb0b0` | Typed specialists / mission planning |
| 30 | `config/__init__.py` | 787 bytes; `961f27cef4fa`; 6 Python declarations | Owner preferences / configuration schema |
| 31 | `config/jarvis.ico` | 72927 bytes; `ea10c08932be` | Owner preferences / configuration schema |
| 32 | `core/__init__.py` | 0 bytes; `e3b0c44298fc`; 0 Python declarations | Runtime / local or live provider orchestration |
| 33 | `core/_smoke_harness.py` | 7639 bytes; `25081959d547`; 10 Python declarations | Runtime / local or live provider orchestration |
| 34 | `core/action_loader.py` | 12720 bytes; `a981269b2ff9`; 15 Python declarations | Runtime / local or live provider orchestration |
| 35 | `core/appidentity.py` | 51407 bytes; `929e613b1822`; 27 Python declarations | Runtime / local or live provider orchestration |
| 36 | `core/audio_devices.py` | 31624 bytes; `35dc403b4f5b`; 21 Python declarations | Runtime / local or live provider orchestration |
| 37 | `core/avatar.py` | 36067 bytes; `e582d3e88913`; 15 Python declarations | Runtime / local or live provider orchestration |
| 38 | `core/avatar_mesh.py` | 15999 bytes; `305682e6166d`; 11 Python declarations | Runtime / local or live provider orchestration |
| 39 | `core/briefing.py` | 2666 bytes; `b9baaee4981e`; 5 Python declarations | Runtime / local or live provider orchestration |
| 40 | `core/cameras.py` | 26947 bytes; `49dd37ea5eea`; 35 Python declarations | Runtime / local or live provider orchestration |
| 41 | `core/cloud.py` | 152373 bytes; `45a35c2a3f3f`; 214 Python declarations | Runtime / local or live provider orchestration |
| 42 | `core/code_checks.py` | 35712 bytes; `28507f9ced23`; 34 Python declarations | Runtime / local or live provider orchestration |
| 43 | `core/confirm.py` | 7646 bytes; `f23b22bc8841`; 10 Python declarations | Runtime / local or live provider orchestration |
| 44 | `core/echo.py` | 13836 bytes; `e63af72cef93`; 13 Python declarations | Runtime / local or live provider orchestration |
| 45 | `core/edition.py` | 870 bytes; `1f5876a6a7ff`; 7 Python declarations | Runtime / local or live provider orchestration |
| 46 | `core/face_model.obj` | 25286 bytes; `aaea216b33c9` | Runtime / local or live provider orchestration |
| 47 | `core/gemini.py` | 41473 bytes; `3e0309ff5888`; 31 Python declarations | Runtime / local or live provider orchestration |
| 48 | `core/hotkey.py` | 6465 bytes; `8ef1155dc08c`; 13 Python declarations | Runtime / local or live provider orchestration |
| 49 | `core/i18n.py` | 2914 bytes; `187557475b41`; 9 Python declarations | Runtime / local or live provider orchestration |
| 50 | `core/inputlock.py` | 12150 bytes; `6d29d65be605`; 27 Python declarations | Runtime / local or live provider orchestration |
| 51 | `core/installed_apps.py` | 18687 bytes; `d1602efd81ab`; 20 Python declarations | Runtime / local or live provider orchestration |
| 52 | `core/installer.py` | 4972 bytes; `ab591b58cb3c`; 3 Python declarations | Runtime / local or live provider orchestration |
| 53 | `core/language.py` | 12338 bytes; `1ac698379a04`; 15 Python declarations | Runtime / local or live provider orchestration |
| 54 | `core/lazyimport.py` | 6857 bytes; `2dee5aafca74`; 8 Python declarations | Runtime / local or live provider orchestration |
| 55 | `core/llm_client.py` | 21886 bytes; `54734db111f1`; 13 Python declarations | Runtime / local or live provider orchestration |
| 56 | `core/openpages.py` | 7607 bytes; `88d2562cdfc1`; 11 Python declarations | Runtime / local or live provider orchestration |
| 57 | `core/oskey.py` | 8667 bytes; `f51d2adcf761`; 11 Python declarations | Runtime / local or live provider orchestration |
| 58 | `core/outcome.py` | 13491 bytes; `cfceec76ad8a`; 10 Python declarations | Runtime / local or live provider orchestration |
| 59 | `core/paths.py` | 3063 bytes; `488a7faff804`; 11 Python declarations | Runtime / local or live provider orchestration |
| 60 | `core/phonegate.py` | 2186 bytes; `245d0c7cb995`; 13 Python declarations | Runtime / local or live provider orchestration |
| 61 | `core/platform_support.py` | 9211 bytes; `a854784408ca`; 8 Python declarations | Runtime / local or live provider orchestration |
| 62 | `core/plugin_loader.py` | 18054 bytes; `85504e73b2a8`; 17 Python declarations | Runtime / local or live provider orchestration |
| 63 | `core/prompt.txt` | 11405 bytes; `d44a83a20d2d` | Runtime / local or live provider orchestration |
| 64 | `core/qt/QtCore.py` | 828 bytes; `62b0e2295451`; 1 Python declarations | Runtime / local or live provider orchestration |
| 65 | `core/qt/QtGui.py` | 496 bytes; `013639b34788`; 1 Python declarations | Runtime / local or live provider orchestration |
| 66 | `core/qt/QtMultimedia.py` | 715 bytes; `60772bcd6dab`; 1 Python declarations | Runtime / local or live provider orchestration |
| 67 | `core/qt/QtMultimediaWidgets.py` | 736 bytes; `0886456f761c`; 1 Python declarations | Runtime / local or live provider orchestration |
| 68 | `core/qt/QtNetwork.py` | 492 bytes; `4daaa8cf9465`; 1 Python declarations | Runtime / local or live provider orchestration |
| 69 | `core/qt/QtOpenGL.py` | 505 bytes; `cb81fb97bbd1`; 1 Python declarations | Runtime / local or live provider orchestration |
| 70 | `core/qt/QtWidgets.py` | 508 bytes; `755d31b63197`; 1 Python declarations | Runtime / local or live provider orchestration |
| 71 | `core/qt/__init__.py` | 5732 bytes; `be0eec4945b7`; 10 Python declarations | Runtime / local or live provider orchestration |
| 72 | `core/region.py` | 2701 bytes; `0a5cdd1ae921`; 1 Python declarations | Runtime / local or live provider orchestration |
| 73 | `core/routines/__init__.py` | 1027 bytes; `8354b43d3cc5`; 0 Python declarations | Runtime / local or live provider orchestration |
| 74 | `core/routines/desktop.py` | 4521 bytes; `5050f8513028`; 9 Python declarations | Runtime / local or live provider orchestration |
| 75 | `core/routines/engine.py` | 18986 bytes; `41ba8ff259f3`; 36 Python declarations | Runtime / local or live provider orchestration |
| 76 | `core/routines/rules.py` | 6271 bytes; `e9d565c864c2`; 6 Python declarations | Runtime / local or live provider orchestration |
| 77 | `core/screenact.py` | 76073 bytes; `c357ed8ff882`; 75 Python declarations | Runtime / local or live provider orchestration |
| 78 | `core/screenview.py` | 132252 bytes; `09cd6d283d2c`; 101 Python declarations | Runtime / local or live provider orchestration |
| 79 | `core/secretstore.py` | 9061 bytes; `f79f8ac5d8bc`; 17 Python declarations | Runtime / local or live provider orchestration |
| 80 | `core/sensors.py` | 3346 bytes; `7216fd43b32d`; 8 Python declarations | Runtime / local or live provider orchestration |
| 81 | `core/service.py` | 681 bytes; `4189519c14f2`; 3 Python declarations | Runtime / local or live provider orchestration |
| 82 | `core/situation.py` | 3163 bytes; `d4611560b181`; 6 Python declarations | Runtime / local or live provider orchestration |
| 83 | `core/speech_languages.py` | 4399 bytes; `f3d225606e9f`; 8 Python declarations | Runtime / local or live provider orchestration |
| 84 | `core/stt.py` | 4060 bytes; `17976dec1585`; 6 Python declarations | Runtime / local or live provider orchestration |
| 85 | `core/tasks/__init__.py` | 1016 bytes; `b303fce8da95`; 0 Python declarations | Runtime / local or live provider orchestration |
| 86 | `core/tasks/agents.py` | 4615 bytes; `d8ca2ba3ca4a`; 4 Python declarations | Runtime / local or live provider orchestration |
| 87 | `core/tasks/brain.py` | 7710 bytes; `56641aaf705b`; 8 Python declarations | Runtime / local or live provider orchestration |
| 88 | `core/tasks/desktop.py` | 4064 bytes; `c6fdae4a2108`; 9 Python declarations | Runtime / local or live provider orchestration |
| 89 | `core/tasks/engine.py` | 24789 bytes; `c3b3dd32ff3a`; 29 Python declarations | Runtime / local or live provider orchestration |
| 90 | `core/tasks/research.py` | 36905 bytes; `6b3d8104afb6`; 44 Python declarations | Runtime / local or live provider orchestration |
| 91 | `core/tasks/store.py` | 5245 bytes; `62f8087c3719`; 16 Python declarations | Runtime / local or live provider orchestration |
| 92 | `core/tasks/tools.py` | 11410 bytes; `ba3f3bfff512`; 11 Python declarations | Runtime / local or live provider orchestration |
| 93 | `core/tasks/web.py` | 7559 bytes; `a7b71a9001c0`; 8 Python declarations | Runtime / local or live provider orchestration |
| 94 | `core/tls.py` | 2961 bytes; `7353e05f9455`; 4 Python declarations | Runtime / local or live provider orchestration |
| 95 | `core/tts.py` | 16540 bytes; `1de291decabe`; 26 Python declarations | Runtime / local or live provider orchestration |
| 96 | `core/undo.py` | 4330 bytes; `b52a0a112d9a`; 7 Python declarations | Runtime / local or live provider orchestration |
| 97 | `core/user_dirs.py` | 4559 bytes; `4d1e6c43aee6`; 5 Python declarations | Runtime / local or live provider orchestration |
| 98 | `core/viseme.py` | 11039 bytes; `1bd7a9739b4e`; 10 Python declarations | Runtime / local or live provider orchestration |
| 99 | `core/wake_word.py` | 9807 bytes; `a483be68b9e1`; 13 Python declarations | Runtime / local or live provider orchestration |
| 100 | `core/weather_met.py` | 19720 bytes; `2d9370d654e8`; 19 Python declarations | Runtime / local or live provider orchestration |
| 101 | `core/writing.py` | 1325 bytes; `57b12d93f740`; 2 Python declarations | Runtime / local or live provider orchestration |
| 102 | `dashboard/__init__.py` | 0 bytes; `e3b0c44298fc`; 0 Python declarations | Authenticated companion / dashboard |
| 103 | `dashboard/server.py` | 60268 bytes; `5355d250a036`; 53 Python declarations | Authenticated companion / dashboard |
| 104 | `dashboard/static/app.html` | 28903 bytes; `db6bab51a371` | Authenticated companion / dashboard |
| 105 | `dashboard/static/crypto-js.min.js` | 60819 bytes; `769a555de553` | Authenticated companion / dashboard |
| 106 | `dashboard/static/login.html` | 6647 bytes; `7619f310e29a` | Authenticated companion / dashboard |
| 107 | `gui/__init__.py` | 364 bytes; `1311f4dd1f2e`; 0 Python declarations | M-CORE HUD / native desktop UI |
| 108 | `gui/hud.py` | 52628 bytes; `b8764ad35794`; 25 Python declarations | M-CORE HUD / native desktop UI |
| 109 | `gui/lock_screen.py` | 12237 bytes; `92d1aae28601`; 20 Python declarations | M-CORE HUD / native desktop UI |
| 110 | `gui/look.py` | 29425 bytes; `5a5e858384e1`; 50 Python declarations | M-CORE HUD / native desktop UI |
| 111 | `gui/metrics.py` | 8721 bytes; `c8a1aa8c45f8`; 10 Python declarations | M-CORE HUD / native desktop UI |
| 112 | `gui/overlays.py` | 82159 bytes; `8255a6118f0c`; 83 Python declarations | M-CORE HUD / native desktop UI |
| 113 | `gui/providers_panel.py` | 55446 bytes; `8dee62f0d6de`; 50 Python declarations | M-CORE HUD / native desktop UI |
| 114 | `gui/reactor.py` | 15846 bytes; `d38b24373543`; 12 Python declarations | M-CORE HUD / native desktop UI |
| 115 | `gui/style.py` | 6557 bytes; `893934a53e68`; 9 Python declarations | M-CORE HUD / native desktop UI |
| 116 | `gui/theme.py` | 7397 bytes; `437aa1c60e18`; 8 Python declarations | M-CORE HUD / native desktop UI |
| 117 | `gui/widgets.py` | 72786 bytes; `49d6b132cd6b`; 129 Python declarations | M-CORE HUD / native desktop UI |
| 118 | `gui/window.py` | 148324 bytes; `a5d8c0232b68`; 149 Python declarations | M-CORE HUD / native desktop UI |
| 119 | `locales/en.json` | 1015 bytes; `eed7d62fc223` | Language detection / localized labels |
| 120 | `locales/names/language_names.json` | 19197 bytes; `29f45633adff` | Language detection / localized labels |
| 121 | `main.py` | 158542 bytes; `e269e2f2d6ea`; 92 Python declarations | Windows entry point / runtime and HUD wiring |
| 122 | `memory/__init__.py` | 16 bytes; `1a53be42e3bb`; 0 Python declarations | Private local memory / recall / routines |
| 123 | `memory/config_manager.py` | 28128 bytes; `e3ef30b3cbd7`; 65 Python declarations | Private local memory / recall / routines |
| 124 | `memory/memory_manager.py` | 18688 bytes; `3ecf5a9d8048`; 20 Python declarations | Private local memory / recall / routines |
| 125 | `models/face/LICENSE-SFace-Apache-2.0.txt` | 11358 bytes; `cfc7749b96f6` | External asset or model review |
| 126 | `models/face/LICENSE-YuNet-MIT.txt` | 1085 bytes; `c83b8120c50c` | External asset or model review |
| 127 | `models/face/NOTICE.md` | 843 bytes; `0b99b8c4afd6` | External asset or model review |
| 128 | `models/face/face_detection_yunet_2023mar.onnx` | 232589 bytes; `8f2383e4dd3c` | External asset or model review |
| 129 | `models/face/face_recognition_sface_2021dec_int8.onnx` | 9896933 bytes; `2b0e941e6f16` | External asset or model review |
| 130 | `models/hands/LICENSE-Apache-2.0.txt` | 11357 bytes; `58d1e17ffe51` | External asset or model review |
| 131 | `models/hands/NOTICE.md` | 792 bytes; `f485bc61093a` | External asset or model review |
| 132 | `models/hands/handpose_estimation_mediapipe_2023feb.onnx` | 4099621 bytes; `db0898ae717b` | External asset or model review |
| 133 | `models/hands/palm_detection_mediapipe_2023feb.onnx` | 3905734 bytes; `78ff51c38496` | External asset or model review |
| 134 | `plugins/__init__.py` | 0 bytes; `e3b0c44298fc`; 0 Python declarations | Owner-reviewed capability plugins |
| 135 | `plugins/_template.py` | 2898 bytes; `37d96158c7f9`; 1 Python declarations | Owner-reviewed capability plugins |
| 136 | `providers/__init__.py` | 291 bytes; `d73671149792`; 0 Python declarations | Voice / task model adapters |
| 137 | `providers/_tests.py` | 45188 bytes; `729a7964983f`; 70 Python declarations | Voice / task model adapters |
| 138 | `providers/audio.py` | 7596 bytes; `5686175d6943`; 10 Python declarations | Voice / task model adapters |
| 139 | `providers/base.py` | 16665 bytes; `5e6315c1a796`; 25 Python declarations | Voice / task model adapters |
| 140 | `providers/engine_pipeline.py` | 54228 bytes; `7b9a41b06266`; 45 Python declarations | Voice / task model adapters |
| 141 | `providers/llm_openai.py` | 34900 bytes; `cabd8102b53b`; 23 Python declarations | Voice / task model adapters |
| 142 | `providers/registry.py` | 8568 bytes; `5d85e33920c2`; 11 Python declarations | Voice / task model adapters |
| 143 | `providers/schema.py` | 20824 bytes; `4d5f2c06aa52`; 12 Python declarations | Voice / task model adapters |
| 144 | `providers/stt_whisper.py` | 17791 bytes; `42db4b9d8811`; 14 Python declarations | Voice / task model adapters |
| 145 | `providers/tts_elevenlabs.py` | 13475 bytes; `8aff2d8ec54b`; 18 Python declarations | Voice / task model adapters |
| 146 | `providers/tts_piper.py` | 22779 bytes; `6c0f3b408650`; 23 Python declarations | Voice / task model adapters |
| 147 | `providers/tts_system.py` | 18586 bytes; `5613d22d0aa9`; 19 Python declarations | Voice / task model adapters |
| 148 | `readme.md` | 103718 bytes; `c9b9a1e34a9a` | Project documentation / licensing / setup |
| 149 | `requirements.txt` | 9477 bytes; `19fc0e9bba03` | Project documentation / licensing / setup |
| 150 | `setup.py` | 6055 bytes; `c0d70adf085e`; 4 Python declarations | Project documentation / licensing / setup |
| 151 | `tools/test_window_control.py` | 8270 bytes; `9492fd1272c5`; 3 Python declarations | Tool registry / evidence / acceptance support |
| 152 | `ui.py` | 13932 bytes; `c76cee3d2fd0`; 64 Python declarations | Windows entry point / runtime and HUD wiring |
