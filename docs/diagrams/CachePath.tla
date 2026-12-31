---------------------- MODULE CachePath ----------------------
VARIABLES stage, statMatches, checked
vars == <<stage, statMatches, checked>>
Init == /\ stage = "start" /\ statMatches \in BOOLEAN /\ checked = FALSE
Gate == /\ stage = "start"
        /\ stage' = IF statMatches THEN "yes" ELSE "no"
        /\ UNCHANGED <<statMatches, checked>>
Work == /\ stage = "yes" /\ stage' = "work"
        /\ UNCHANGED <<statMatches, checked>>
Check == /\ stage = "work" /\ stage' = "check"
         /\ checked' \in BOOLEAN /\ UNCHANGED statMatches
Finish == /\ stage = "check"
          /\ stage' = IF checked THEN "done" ELSE "failed"
          /\ UNCHANGED <<statMatches, checked>>
Stop == /\ stage \in {"done", "no", "failed"} /\ UNCHANGED vars
Invalidate == /\ stage = "work" /\ stage' = "no"
        /\ checked' = FALSE /\ UNCHANGED statMatches
Next == Invalidate \/ Gate \/ Work \/ Check \/ Finish \/ Stop
Prerequisite == stage \in {"yes", "work", "check", "done"} => statMatches
Completion == stage = "done" => (statMatches /\ checked)
NoFalseSuccess == stage = "failed" => ~checked
========================================================================
