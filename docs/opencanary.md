# Connect an OpenCanary sensor

Use a network and VM you control. Do not expose decoys on the public internet for this portfolio lab.
OpenCanary is maintained separately by [Thinkst](https://github.com/thinkst/opencanary). Install it following its official installation instructions and produce JSON Lines logs.

Set a unique `device.node_id` per sensor and configure the built-in PyLogger file handler:

```json
{
  "device.node_id": "lab-sensor-01",
  "logger": {
    "class": "PyLogger",
    "kwargs": {
      "handlers": {
        "file": {
          "class": "logging.FileHandler",
          "filename": "/var/tmp/opencanary.log"
        }
      }
    }
  }
}
```

This is a **configuration fragment**, to be merged into the sensor's working configuration, not a complete OpenCanary config. Use high ports and an isolated lab topology. Follow the upstream documentation for service modules and privileges. The original logfile can contain credentials; protect it, do not use real credentials, and dispose of it in accordance with your lab policy. CanaryMesh's collector removes raw logdata before forwarding.
Use distinct checkpoint files for distinct sources. The API authenticates ingestion with a token; bind it to localhost and do not expose the workstation directly.

Run the collector on the same workstation with authorized access to the logfile:

```bash
python collector.py /var/tmp/opencanary.log --checkpoint .data/sensor-01.json --follow
```

OpenCanary documents its event format and file logging [here](https://github.com/thinkst/opencanary/blob/master/docs/starting/opencanary.rst).
