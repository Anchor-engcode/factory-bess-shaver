# EV Digital Twin Simulation

A professional, industry-inspired **Electric Vehicle Battery Management System + Digital Twin** simulation built with Python 3.12+.

Modelled after real software used at **Tesla, Tata Motors, BYD, Rivian, Bosch, Continental, NXP, and Tier-1 automotive suppliers**.

---

## Architecture

```
ev_digital_twin/
│
├── battery/                  ← Cell, Module, Pack — OCV, EKF, aging
│   └── battery_model.py
│
├── bms/                      ← BMS controller, cell balancing
│   ├── bms_controller.py
│   └── balancing.py
│
├── thermal/                  ← Thermal model, liquid/air/passive cooling
│   └── thermal_manager.py
│
├── motor/                    ← PMSM / BLDC / DC motor + inverter
│   └── motor_model.py
│
├── controllers/              ← PID speed & torque controllers, FOC ref
│   └── motor_controller.py
│
├── vehicle/                  ← Longitudinal dynamics + drive cycles
│   └── vehicle_dynamics.py
│
├── can_bus/                  ← Virtual CAN bus, arbitration, DTC frames
│   └── can_bus.py
│
├── rtos/                     ← FreeRTOS-inspired scheduler, queues, mutexes
│   └── rtos_scheduler.py
│
├── embedded/                 ← ADC, PWM, GPIO, DMA, UART, SPI, I2C
│   └── embedded_peripherals.py
│
├── diagnostics/              ← DTC generation, sensor fault monitoring
│   └── diagnostics.py
│
├── safety/                   ← HV safety state machine, contactor, IMD
│   └── safety_systems.py
│
├── data_logging/             ← CSV/JSON data logger
│   └── data_logger.py
│
├── visualization/            ← Matplotlib dashboard, heatmaps, RTOS gantt
│   └── visualizer.py
│
├── config/
│   └── config.yaml           ← All parameters — no code change required
│
├── tests/
│   └── test_all.py           ← 52 unit + integration + stress tests
│
└── main.py                   ← Entry point
```

---

## Installation

```bash
pip install numpy matplotlib pyyaml pytest
```

---

## Usage

```bash
# Standard simulation (mixed drive cycle, 600s)
python main.py

# Highway cycle, 300 seconds
python main.py --cycle highway --duration 300

# Urban cycle
python main.py --cycle urban

# Run all 52 unit tests
python main.py --test
# or:
python -m pytest tests/test_all.py -v
```

---

## Subsystem Detail

### Battery Model (`battery/battery_model.py`)
- **OCV Table**: NMC chemistry, 21-point lookup with temperature correction (−1 mV/°C)
- **Thevenin Equivalent Circuit**: R0 + R1C1 branch per cell
- **SOC**: Coulomb counting (primary) + Extended Kalman Filter (EKF) for estimation
- **SOH**: Capacity fade + internal resistance growth per equivalent cycle
- **Aging**: Cycle-dependent `_eff_capacity` and `_eff_r0` degradation
- **Self-discharge**: Configurable rate (default 3×10⁻⁵/hr)
- **Cell hierarchy**: Cell → Module → Pack (series strings × parallel strings)

### BMS Controller (`bms/bms_controller.py`)
- Overvoltage / Undervoltage / Overcurrent / Overtemperature / Thermal Runaway detection
- Current derating (temperature + SOC-based)
- Precharge sequence with configurable time
- HV isolation monitoring (IMD)
- Automotive DTC generation (P0A0A, P0A1C, P1A3E, U0100, etc.)
- Contactor state machine

### Cell Balancing (`bms/balancing.py`)
- **Passive**: Bleeder resistor per cell — heat-generating, simple
- **Active**: Flying-capacitor cell-to-cell transfer — energy-conserving
- Configurable threshold (default 10 mV imbalance)

### Thermal Management (`thermal/thermal_manager.py`)
- Lumped-parameter model with configurable thermal mass
- Cooling modes: **passive**, **forced air**, **liquid cooling**
- Thermostat-based fan/pump duty control
- Module temperature gradient (Gaussian hotspot model)
- Thermal runaway detection and latching
- Power derating factor output

### Motor Model (`motor/motor_model.py`)
- Supports **DC**, **BLDC**, **PMSM** (configured in `config.yaml`)
- dq-axis scalar approximation for PMSM
- Back-EMF, torque constant, copper/iron/friction losses
- Flux-weakening region (above base speed)
- 3-phase inverter: MOSFET / IGBT / GaN switching + conduction losses
- Regenerative braking: negative torque → generator mode → negative DC bus current

### Motor Controller (`controllers/motor_controller.py`)
- **Speed mode**: PID outer loop → torque demand → current inner loop
- **Torque mode**: Direct torque with ramp-rate limiting
- Anti-windup integrator
- Derivative filter (low-pass)
- Regenerative braking torque command

### Vehicle Dynamics (`vehicle/vehicle_dynamics.py`)
- Aerodynamic drag (½ρCdAv²)
- Rolling resistance (Crr × mg)
- Road grade force
- Gear ratio + drivetrain efficiency
- Regenerative braking split (regen fraction × friction brake fraction)
- Drive cycles: **urban** (ECE-15 inspired), **highway** (HWFET inspired), **mixed**
- Energy consumption tracking: Wh/km

### CAN Bus (`can_bus/can_bus.py`)
- Virtual CAN 2.0B (11-bit ID), 500 kbps
- ID-priority arbitration (lower ID = higher priority)
- Nodes: BMS, VCU, MCU, Dashboard, Charger
- Frame types: SOC/SOH, Voltage, Current, Temperature, Motor, DTC
- Error frame injection (configurable error rate)
- Bus-load estimation, timeout detection per node

### FreeRTOS Scheduler (`rtos/rtos_scheduler.py`)
- Priority-based cooperative scheduler (TaskPriority: IDLE→REALTIME)
- Periodic tasks with deadline miss tracking
- RTOSQueue (FIFO, bounded)
- RTOSMutex (exclusive lock with holder tracking)
- RTOSSemaphore (counting, binary)
- RTOSEventGroup (32-bit flags)
- Interrupt simulation (FAULT_IRQ, ADC_COMPLETE, EMERGENCY_STOP)
- Per-task CPU usage, average/max runtime

### Embedded Peripherals (`embedded/embedded_peripherals.py`)
| Peripheral | Description |
|-----------|-------------|
| ADC | 12-bit, oversampling (×16), IIR filter, Gaussian noise |
| PWM | Motor gate drive, fan, pump — 20 kHz, 10-bit |
| GPIO | Contactors, relays, LEDs, ESTOP input |
| DMA | Bulk ADC → SRAM transfer |
| UART | 115200-baud debug logger |
| SPI | LTC6811-style cell monitor interface |
| I2C | BQ769x0-style monitoring IC (400 kHz) |

### Diagnostics (`diagnostics/diagnostics.py`)
Full DTC library covering:
- **P0Axx** – Electrical (OV, UV, OC, OT, Isolation)
- **P1Axx** – Thermal Runaway
- **U01xx** – CAN Timeout / Packet Loss
- **B00xx** – System (Precharge, Contactor Weld, Emergency)
- **C0Axx** – SOC/SOH Divergence, Imbalance

### Safety Systems (`safety/safety_systems.py`)
IEC 61851 / ISO 6469-3 inspired state machine:
```
INIT → PRECHARGE → READY → RUNNING
                          ↓ (fault)
                        FAULT → (recovery) → READY
                          ↓ (critical)
                       EMERGENCY / SAFE (latched)
```
- Main contactor + precharge relay sequencing
- HV interlock and IMD monitoring
- Emergency shutdown: thermal runaway, overcurrent, isolation fault

---

## Configuration (`config/config.yaml`)

All parameters configurable without touching code:

```yaml
battery:
  cell_capacity_ah: 2.2
  initial_soc: 0.95
  aging:
    enabled: true

motor:
  type: PMSM      # DC | BLDC | PMSM
  rated_power_kw: 150

thermal:
  cooling_mode: liquid   # passive | forced_air | liquid

balancing:
  mode: active    # none | passive | active

vehicle:
  drive_cycle: mixed   # urban | highway | mixed
```

---

## Output Files

After each run:
- `logs/simulation_log.csv` — full timestep data
- `logs/simulation_log.json` — same data in JSON
- `plots/dashboard.png` — 18-panel engineering dashboard
- `plots/rtos_tasks.png` — RTOS CPU usage + deadline misses
- `plots/cell_heatmap.png` — cell voltage spatial map
- `plots/motor_eff_map.png` — PMSM efficiency map (contour)
- `plots/soc_estimation.png` — EKF vs true SOC + RMSE
- `plots/can_traffic.png` — CAN frame count + bus load

---

## Tests

```bash
python -m pytest tests/test_all.py -v
```

52 tests covering:
- OCV model, cell model, battery pack
- Passive + active balancing
- Thermal runaway, derating, cooling modes
- Motor speed/torque/regen
- PID controller
- Vehicle dynamics + drive cycles
- CAN arbitration, encode/decode, error frames
- RTOS queue, mutex, semaphore, task scheduling
- Diagnostics DTC generation + clearing
- Safety state machine
- Fault injection
- Stress test (100-step full pipeline)
- Data logger CSV export

---

## Key Engineering Concepts Demonstrated

| Concept | Implementation |
|---------|---------------|
| Thevenin Cell Model | R0 + R1C1, temperature-dependent |
| Extended Kalman Filter | Per-cell SOC estimation |
| Capacity Fade | Cycle-count aging model |
| Field-Oriented Control (FOC) | dq-axis torque/flux decoupling reference |
| SVPWM | Modulation index from voltage demand |
| IGBT Switching Losses | Energy-per-switch × Isw × fsw |
| Flux Weakening | Torque limit above base speed |
| ISO 26262 | Fault detection, DTC generation, safe state |
| FreeRTOS | Priority scheduler, queues, mutexes, semaphores |
| CAN 2.0B | Frame arbitration, DLC, error frames |
| ADC Oversampling | SNR gain = 3 dB per doubling |
| DMA | CPU-free ADC→SRAM block transfer |

---

## Author
Built for educational + competitive use. Inspired by real BMS/MCU firmware at Tesla, Tata Motors, BYD, Bosch Automotive, NXP, and Continental.
