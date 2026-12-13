#!/bin/bash
set -eu
cd /home/manuel/data/inkling/models/Inkling-2-Mini
sha256sum config.json hf_quant_config.json model-00001-of-00001.safetensors model.safetensors.index.json mtp.safetensors tokenizer.json
