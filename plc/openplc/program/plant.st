(*
   Blauwater Water-Treatment Plant - PLC-01 control program
   IEC 61131-3 Structured Text, for the OpenPLC runtime.

   Modbus mapping (see common/otlab/regmap.py - the single source of truth):
     %QX  coils            : actuators (0..6), mode flags (10..15), status (20..27)
     %QW  holding registers: setpoints (0..6), sensors (20..27), status (40..44)

   The program runs ONLY genuine control logic. The CTF flags are materialised
   by the external field agent (plant simulator), so this program contains no
   flag data and behaves identically to the Python soft-PLC.

   Coil -> %QX byte.bit :  coil N  =>  %QX(N/8).(N mod 8)
     coil 0  = %QX0.0 ... coil 6 = %QX0.6
     coil 10 = %QX1.2 ... coil 15 = %QX1.7
     coil 20 = %QX2.4 ... coil 27 = %QX3.3
*)

PROGRAM prog0
  VAR
    (* actuator outputs *)
    PumpRaw        AT %QX0.0 : BOOL;
    PumpDist       AT %QX0.1 : BOOL;
    ValveInlet     AT %QX0.2 : BOOL;
    ValveOutlet    AT %QX0.3 : BOOL;
    Doser          AT %QX0.4 : BOOL;
    UvLamp         AT %QX0.5 : BOOL;
    AlarmOut       AT %QX0.6 : BOOL;
    (* control-mode flags (externally writable) *)
    MaintMode      AT %QX1.2 : BOOL;
    Interlock      AT %QX1.3 : BOOL;
    ManPumpRaw     AT %QX1.4 : BOOL;
    ManPumpDist    AT %QX1.5 : BOOL;
    ManValveInlet  AT %QX1.6 : BOOL;
    ManValveOutlet AT %QX1.7 : BOOL;
    (* status bits *)
    StRunning      AT %QX2.4 : BOOL;
    StRawLow       AT %QX2.5 : BOOL;
    StRawHigh      AT %QX2.6 : BOOL;
    StCleanLow     AT %QX2.7 : BOOL;
    StCleanHigh    AT %QX3.0 : BOOL;
    StOverflow     AT %QX3.1 : BOOL;
    StAlarm        AT %QX3.2 : BOOL;
    StInterlockOk  AT %QX3.3 : BOOL;

    (* setpoints / commands (HMI writes, we read) *)
    SpRawLow       AT %QW0  : INT;
    SpRawHigh      AT %QW1  : INT;
    SpCleanLow     AT %QW2  : INT;
    SpCleanHigh    AT %QW3  : INT;
    CmdRun         AT %QW4  : INT;
    CmdDoseRate    AT %QW5  : INT;
    CmdFlowTarget  AT %QW6  : INT;
    (* live sensors (field agent writes, we read) *)
    SensRaw        AT %QW20 : INT;
    SensClean      AT %QW21 : INT;
    SensFlow       AT %QW22 : INT;
    SensPressure   AT %QW23 : INT;
    SensTemp       AT %QW24 : INT;
    SensTurb       AT %QW25 : INT;
    SensPh         AT %QW26 : INT;
    SensChem       AT %QW27 : INT;
    (* status / computed outputs (we write) *)
    PlantState     AT %QW40 : INT;
    ScanCount      AT %QW41 : INT;
    PumpRawStarts  AT %QW42 : INT;
    UptimeS        AT %QW43 : INT;
    AlarmsReg      AT %QW44 : INT;

    (* internals *)
    FirstScan     : BOOL := TRUE;
    Running       : BOOL;
    Alarms        : INT;
    PumpRawPrev   : BOOL;
    UnsafeLatched : BOOL;
    SecTimer      : TON;
  END_VAR

  (* ---- one-time initialisation (defaults; external writes persist after) --- *)
  IF FirstScan THEN
    Interlock     := TRUE;
    SpRawLow      := 200;
    SpRawHigh     := 850;
    SpCleanLow    := 300;
    SpCleanHigh   := 900;
    CmdRun        := 1;
    CmdDoseRate   := 40;
    CmdFlowTarget := 600;
    FirstScan     := FALSE;
  END_IF;

  Running := (CmdRun = 1);

  (* ---- actuator control ------------------------------------------------- *)
  IF NOT Running THEN
    PumpRaw := FALSE; PumpDist := FALSE; ValveInlet := FALSE;
    ValveOutlet := FALSE; Doser := FALSE; UvLamp := FALSE;

  ELSIF MaintMode THEN
    (* manual mode: operator/attacker drives actuators directly. Only the
       high-level interlock still protects the tank - if it is enabled. *)
    PumpRaw := ManPumpRaw; PumpDist := ManPumpDist;
    ValveInlet := ManValveInlet; ValveOutlet := ManValveOutlet;
    IF Interlock AND (SensRaw >= 980) THEN
      PumpRaw := FALSE; ValveInlet := FALSE;
    END_IF;

  ELSE
    (* automatic hysteresis control around the setpoints *)
    IF SensRaw <= SpRawLow THEN
      PumpRaw := TRUE; ValveInlet := TRUE;
    ELSIF SensRaw >= SpRawHigh THEN
      PumpRaw := FALSE; ValveInlet := FALSE;
    END_IF;
    IF Interlock AND (SensRaw >= 980) THEN   (* safety interlock *)
      PumpRaw := FALSE; ValveInlet := FALSE;
    END_IF;
    IF SensClean >= SpCleanHigh THEN
      PumpDist := TRUE; ValveOutlet := TRUE;
    ELSIF SensClean <= SpCleanLow THEN
      PumpDist := FALSE; ValveOutlet := FALSE;
    END_IF;
    Doser := (CmdDoseRate > 0);
    UvLamp := TRUE;
  END_IF;

  (* ---- alarms & safety state ------------------------------------------- *)
  Alarms := 0;
  IF SensRaw   >= 1000 THEN Alarms := Alarms OR 1;  END_IF;
  IF SensClean >= 1000 THEN Alarms := Alarms OR 2;  END_IF;
  IF (SensRaw <= 20) AND Running THEN Alarms := Alarms OR 4; END_IF;
  IF SensTemp  >= 600  THEN Alarms := Alarms OR 8;  END_IF;
  IF NOT Interlock     THEN Alarms := Alarms OR 16; END_IF;

  (* interlock defeated AND tank overflowing -> latch UNSAFE (stays latched) *)
  IF (NOT Interlock) AND (SensRaw >= 1000) THEN
    UnsafeLatched := TRUE;
  END_IF;

  IF UnsafeLatched THEN
    PlantState := 3;
  ELSIF Alarms <> 0 THEN
    PlantState := 2;
  ELSIF Running THEN
    PlantState := 1;
  ELSE
    PlantState := 0;
  END_IF;

  AlarmOut := (Alarms <> 0) OR UnsafeLatched;

  (* ---- counters -------------------------------------------------------- *)
  IF PumpRaw AND (NOT PumpRawPrev) THEN
    PumpRawStarts := PumpRawStarts + 1;
  END_IF;
  PumpRawPrev := PumpRaw;
  ScanCount := ScanCount + 1;

  SecTimer(IN := NOT SecTimer.Q, PT := T#1s);
  IF SecTimer.Q THEN UptimeS := UptimeS + 1; END_IF;

  AlarmsReg := Alarms;

  (* ---- status bit mirror ---------------------------------------------- *)
  StRunning     := Running;
  StRawLow      := (SensRaw <= SpRawLow);
  StRawHigh     := (SensRaw >= SpRawHigh);
  StCleanLow    := (SensClean <= SpCleanLow);
  StCleanHigh   := (SensClean >= SpCleanHigh);
  StOverflow    := (SensRaw >= 1000) OR (SensClean >= 1000);
  StAlarm       := (Alarms <> 0);
  StInterlockOk := Interlock;
END_PROGRAM


CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK task0(INTERVAL := T#100ms, PRIORITY := 0);
    PROGRAM instance0 WITH task0 : prog0;
  END_RESOURCE
END_CONFIGURATION
