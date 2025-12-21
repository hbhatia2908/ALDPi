# ALDPi — ALD Reactor Automation & Diagnostics Platform

## Overview
ALDPi is a custom reactor interface and control platform developed to enable automated atomic layer deposition (ALD) process development under integration-constrained conditions. The system was designed to support ammonia-compatible chemistries for nitride and oxynitride ALD, where standard laboratory reactors and control systems were not suitable due to materials compatibility and diagnostic limitations.

The platform combines single-board computers (SBCs), microcontrollers, and a Python-based control layer to provide precise timing control, modular recipe execution, and real-time diagnostic visibility through integration with a residual gas analyzer (RGA).

This repository contains a **sanitized version** of the control architecture and software, intended to demonstrate automation, control system design, and process development methodology rather than expose proprietary process parameters.


## Motivation & Constraints
Developing ALD processes involving ammonia required reactor materials, sealing strategies, and gas handling configurations that were incompatible with existing tools. In addition, limited visibility into gas-phase reaction products made it difficult to diagnose process behavior during early nitride and oxynitride development.

ALDPi was created to address these challenges by:
- Supporting ammonia-compatible reactor configurations
- Enabling flexible and transparent process sequencing
- Integrating real-time diagnostics to inform process iteration
- Providing a modular control framework suitable for rapid R&D cycles


## System Architecture
The control system is organized around a modular, state-based architecture:

**Python Control Layer**  
  Manages process sequencing, timing logic, safety interlocks, and data logging.
**SBC / Microcontroller Interface**  
  Handles low-level I/O, valve actuation, and communication with reactor hardware.
**Diagnostic Integration**  
  Interfaces with an RGA to monitor gas-phase species during ALD cycles.
**User Interface (GUI)**  
  Provides real-time process visibility and manual control during development and debugging.

This separation allows process logic, hardware drivers, and user interaction to evolve independently as process requirements change.

## Key Capabilities
- Automated execution of ALD recipes with precise timing control  
- Modular support for nitride and oxynitride process development  
- Real-time RGA monitoring to validate precursor delivery and purge behavior  
- Logging and traceability to support reproducibility and debugging  
- Designed for rapid iteration rather than fixed production recipes  

## Repository Structure
ALDPi/
├── controller/ # Core process control logic (Python)
├── ui/ # GUI components
├── drivers/ # Hardware abstraction layers
├── daq/ # Data acquisition and logging utilities
├── docs/ # Architecture diagrams and screenshots
└── examples/ # Example configurations (sanitized)


## Dependencies
- Python 3.x  
- PyQt5  
- NumPy  
- Matplotlib  

Dependencies are listed for completeness; hardware-specific drivers and proprietary interfaces have been excluded or abstracted.


## Usage Notes
This repository is intended for **demonstration and review purposes only**. Configuration files, hardware mappings, and process parameters have been generalized or removed. Example scripts illustrate control flow and architecture but are not intended to run a physical reactor without appropriate safety systems and hardware integration.


## Safety Disclaimer
This software was developed as a research prototype for supervised laboratory use. Operation of vacuum systems, reactive gases, and toxic chemicals requires appropriate engineering controls, interlocks, and safety review. This repository does not constitute a complete or production-ready control system.

---

## Author
**Harshdeep S. Bhatia**  
Process Development Engineer — Thin Films & Automation  

