# DAX Measure Catalogue

All 78 measures from the `_Measures` table, grouped by purpose.

- [Capacity & Utilisation](#capacity--utilisation) (14)
- [Revenue & Pipeline](#revenue--pipeline) (15)
- [Strategic Alignment](#strategic-alignment) (7)
- [Data Quality](#data-quality) (8)
- [Dynamic Text, Titles & Conditional Formatting](#dynamic-text-titles--conditional-formatting) (34)

## Capacity & Utilisation

### Valid Hours
```dax
SUM ( Timecards[Valid_Hours] )
```

### Billable Hours
```dax
SUM ( Timecards[Billable_Hours] )
```

### Utilisation %
```dax
DIVIDE ( [Billable Hours], [Valid Hours] )
```

### Target %
```dax
DIVIDE (
    SUMX (
        VALUES ( Pillars[Pillar] ),
        [Valid Hours] * CALCULATE ( AVERAGE ( Targets[Billable_Utilization_Target] ) )
    ),
    [Valid Hours]
)
```

### Utilisation Gap
```dax
[Utilisation %] - [Target %]
```

### Internal Billable Hours
```dax
CALCULATE ( [Billable Hours], Timecards[Flag_Internal_Billable] = 1 )
```

### Utilisation excl Internal
```dax
DIVIDE ( [Billable Hours] - [Internal Billable Hours], [Valid Hours] )
```

### Active Headcount
```dax
CALCULATE (
    COUNTROWS ( Employees ),
    Employees[Employee_Status] = "Active",
    TREATAS ( VALUES ( Pillars[Pillar] ), Employees[Pillar] )
)
```

### Active Projects
```dax
CALCULATE (
    COUNTROWS ( Projects ),
    Projects[Project_Status] = "Active",
    TREATAS ( VALUES ( Pillars[Pillar] ), Projects[Pillar] )
)
```

### Projects per Head
```dax
DIVIDE ( [Active Projects], [Active Headcount] )
```

### Avg Projects per Head
```dax
CALCULATE ( [Projects per Head], ALL ( Pillars ) )
```

### Current Pipeline
```dax
SUM ( Opportunities[Current_Weighted_USD] )
```

### Pipeline per Head
```dax
DIVIDE ( [Current Pipeline], [Active Headcount] )
```

### Capacity Signal
```dax
VAR Gap = [Utilisation Gap]
VAR Load = [Projects per Head]
VAR Pipe = [Pipeline per Head]
VAR AvgLoad = CALCULATE ( [Projects per Head], ALL ( Pillars ) )
VAR AvgPipe = CALCULATE ( [Pipeline per Head], ALL ( Pillars ) )
RETURN
    IF (
        HASONEVALUE ( Pillars[Pillar] ) && NOT ISBLANK ( [Valid Hours] ),
        SWITCH (
            TRUE (),
            Gap >= 0 && Load >= AvgLoad, "PRESSURE",
            Load < AvgLoad / 2 && Pipe >= AvgPipe, "SPARE NOW, PIPELINE HEAVY",
            Gap < -0.05, "UNDER-USED",
            "WITHIN RANGE"
        )
    )
```

## Revenue & Pipeline

### Forecast Revenue
```dax
SUM ( BudgetActuals[Forecast_Revenue_USD] )
```

### Actual Revenue
```dax
SUM ( BudgetActuals[Actual_Revenue_USD] )
```

### Revenue Variance
```dax
[Actual Revenue] - [Forecast Revenue]
```

### Revenue Variance %
```dax
DIVIDE ( [Revenue Variance], [Forecast Revenue] )
```

### Project Budget
```dax
CALCULATE (
    SUM ( Projects[Budget_USD] ),
    TREATAS ( VALUES ( Pillars[Pillar] ), Projects[Pillar] )
)
```

### Budget Burn %
```dax
DIVIDE ( [Actual Revenue], [Project Budget] )
```

### Open Pipeline
```dax
CALCULATE ( SUM ( Opportunities[Weighted_Pipeline_USD] ), Opportunities[Is_Open] = 1 )
```

### Stale Pipeline
```dax
SUM ( Opportunities[Stale_Weighted_USD] )
```

### Stale %
```dax
DIVIDE ( [Stale Pipeline], [Open Pipeline] )
```

### Open Deals
```dax
SUM ( Opportunities[Is_Open] )
```

### Stale Deals
```dax
SUM ( Opportunities[Is_Stale] )
```

### Won Value
```dax
CALCULATE ( SUM ( Opportunities[NNB_Value_USD] ), Opportunities[Stage] = "Won" )
```

### Pipeline Share
```dax
DIVIDE ( [Open Pipeline], CALCULATE ( [Open Pipeline], ALL ( Pillars ) ) )
```

### Win Rate
```dax
DIVIDE (
    CALCULATE ( COUNTROWS ( Opportunities ), Opportunities[Stage] = "Won" ),
    CALCULATE ( COUNTROWS ( Opportunities ), Opportunities[Stage] IN { "Won", "Lost" } )
)
```

### Top 2 Client Share
```dax
VAR Top2 = TOPN ( 2, ALL ( Clients[Client] ), [Open Pipeline] )
RETURN
    DIVIDE ( CALCULATE ( [Open Pipeline], Top2 ), CALCULATE ( [Open Pipeline], ALL ( Clients ) ) )
```

## Strategic Alignment

### Completed Activities
```dax
SUM ( Engagements[Completed_Valid] )
```

### Activity Share
```dax
DIVIDE ( [Completed Activities], CALCULATE ( [Completed Activities], ALL ( Priorities ) ) )
```

### Budget by Priority
```dax
CALCULATE (
    SUM ( Projects[Budget_USD] ),
    TREATAS ( VALUES ( Priorities[Strategic_Priority] ), Projects[Strategic_Priority] ),
    TREATAS ( VALUES ( Pillars[Pillar] ), Projects[Pillar] )
)
```

### Budget Share
```dax
DIVIDE ( [Budget by Priority], CALCULATE ( [Budget by Priority], ALL ( Priorities ) ) )
```

### Alignment Index
```dax
DIVIDE ( [Activity Share], [Budget Share] )
```

### Lowest Alignment Index
```dax
MINX ( VALUES ( Priorities[Strategic_Priority] ), [Alignment Index] )
```

### Tag Match Rate
```dax
DIVIDE ( SUM ( Engagements[Tag_Match] ), SUM ( Engagements[Valid_Project] ) )
```

## Data Quality

### Data Confidence %
```dax
DIVIDE (
    COUNTROWS (
        FILTER (
            Timecards,
            Timecards[Include_Util] = 1
                && Timecards[Flag_Billable_Unknown] = 0
                && Timecards[Flag_Internal_Billable] = 0
                && Timecards[Flag_Missing_Project] = 0
        )
    ),
    COUNTROWS ( Timecards )
)
```

### Dup Rows
```dax
SUM ( Timecards[Flag_In_Dup_Group] )
```

### Recovered IDs
```dax
SUM ( Timecards[Flag_EmpID_Recovered] )
```

### Missing Project TC
```dax
SUM ( Timecards[Flag_Missing_Project] )
```

### Invalid Hours
```dax
SUM ( Timecards[Flag_Invalid_Hours] )
```

### Missing Project Fin
```dax
SUM ( BudgetActuals[Flag_Missing_Project] )
```

### Invalid Eng Project
```dax
COUNTROWS ( Engagements ) - SUM ( Engagements[Valid_Project] )
```

### Missing KOL
```dax
SUM ( Engagements[Flag_Missing_KOL] )
```

## Dynamic Text, Titles & Conditional Formatting

### Exec Headline
```dax
VAR Press =
    CONCATENATEX (
        FILTER ( VALUES ( Pillars[Pillar] ), [Capacity Signal] = "PRESSURE" ),
        Pillars[Pillar], ", "
    )
VAR CapacityText =
    IF ( Press <> "", Press & " is under delivery pressure", "No pillar is under delivery pressure" )
VAR RevenueText =
    "revenue is " & FORMAT ( ABS ( [Revenue Variance %] ), "0.0%" )
        & IF ( [Revenue Variance %] < 0, " below", " above" ) & " forecast"
VAR PipelineText =
    FORMAT ( [Stale %], "0%" ) & " of the pipeline is past its close date"
RETURN
    CapacityText & "; " & RevenueText & "; " & PipelineText & "."
```

### Data As At
```dax
"Data as at " & FORMAT ( EOMONTH ( MAX ( BudgetActuals[Month] ), 0 ), "d mmm yyyy" )
```

### Util Subtitle
```dax
"Target " & FORMAT ( [Target %], "0%" ) & " " & IF ( [Utilisation Gap] >= 0, "▲ ", "▼ " ) & FORMAT ( ABS ( [Utilisation Gap] ) * 100, "0.0" ) & " pts"
```

### Revenue Subtitle
```dax
FORMAT ( [Actual Revenue] / 1e6, "$0.00" ) & "M actual vs " & FORMAT ( [Forecast Revenue] / 1e6, "$0.00" ) & "M"
```

### Pipeline Subtitle
```dax
FORMAT ( [Open Deals], "0" ) & " open deals"
```

### Stale Subtitle
```dax
FORMAT ( [Stale Pipeline] / 1e6, "$0.00" ) & "M in " & FORMAT ( [Stale Deals], "0" ) & " deals"
```

### Util Status Colour
```dax
VAR g = [Utilisation Gap]
RETURN SWITCH ( TRUE (), g >= 0, "#2E7D32", g >= -0.05, "#F2A900", "#C62828" )
```

### Revenue Status Colour
```dax
VAR v = [Revenue Variance %]
RETURN SWITCH ( TRUE (), v >= 0, "#2E7D32", v >= -0.05, "#F2A900", "#C62828" )
```

### Stale Status Colour
```dax
VAR s = [Stale %]
RETURN SWITCH ( TRUE (), s <= 0.10, "#2E7D32", s <= 0.20, "#F2A900", "#C62828" )
```

### Alignment Colour
```dax
VAR a = [Alignment Index]
RETURN IF ( a >= 0.8 && a <= 1.2, "#2E7D32", "#F2A900" )
```

### Lowest Alignment Colour
```dax
VAR a = [Lowest Alignment Index]
RETURN IF ( a >= 0.8 && a <= 1.2, "#2E7D32", "#F2A900" )
```

### Confidence Colour
```dax
VAR d = [Data Confidence %]
RETURN SWITCH ( TRUE (), d >= 0.95, "#2E7D32", d >= 0.85, "#F2A900", "#C62828" )
```

### Signal Colour
```dax
SWITCH (
    [Capacity Signal],
    "PRESSURE", "#C62828",
    "UNDER-USED", "#F2A900",
    "SPARE NOW, PIPELINE HEAVY", "#4F81BD",
    "#4A5560"
)
```

### Client Rank Colour
```dax
IF ( RANKX ( ALL ( Clients[Client] ), [Open Pipeline], , DESC ) <= 2, "#1F3864", "#A6AEB8" )
```

### Watchlist Reason
```dax
VAR v = [Revenue Variance %]
VAR b = [Budget Burn %]
VAR s = SELECTEDVALUE ( Projects[Project_Status] )
VAR r =
    IF ( v <= -0.1, "Under forecast 10%+. " )
        & IF ( b > 1, "Billed above total budget. " )
        & IF ( s = "On Hold" && [Actual Revenue] > 0, "On Hold but billing. " )
VAR overdue = IF ( SELECTEDVALUE ( Projects[Flag_Active_Past_End] ) = 1, "Active past end date." )
RETURN
    IF ( HASONEVALUE ( Projects[Project_Code] ) && r <> "", TRIM ( r & overdue ) )
```

### Alignment Subtitle
```dax
1.0 = balanced (band 0.8–1.2)
```

### Confidence Subtitle
```dax
Time entries with no open issue
```

### Title Capacity
```dax
VAR AbovePillars =
    FILTER (
        VALUES ( Pillars[Pillar] ),
        NOT ISBLANK ( [Valid Hours] ) && [Utilisation Gap] >= 0
    )
VAR n = COUNTROWS ( AbovePillars )
VAR names = CONCATENATEX ( AbovePillars, Pillars[Pillar], ", " )
RETURN
    SWITCH (
        TRUE (),
        n = 0, "No pillar is at its billable target",
        n = 1, names & " is the only pillar at or above its billable target",
        names & " are at or above their billable target"
    )
```

### Capacity Headline
```dax
VAR PillarsWithHours =
    FILTER ( VALUES ( Pillars[Pillar] ), NOT ISBLANK ( [Valid Hours] ) )
VAR PressT =
    FILTER ( PillarsWithHours, [Capacity Signal] = "PRESSURE" )
VAR UnderT =
    FILTER ( PillarsWithHours, [Capacity Signal] = "UNDER-USED" )
VAR SpareT =
    FILTER ( PillarsWithHours, [Capacity Signal] = "SPARE NOW, PIPELINE HEAVY" )
VAR PressNames = CONCATENATEX ( PressT, Pillars[Pillar], " and ", Pillars[Pillar], ASC )
VAR UnderNames = CONCATENATEX ( UnderT, Pillars[Pillar], " and ", Pillars[Pillar], ASC )
VAR SpareNames = CONCATENATEX ( SpareT, Pillars[Pillar], " and ", Pillars[Pillar], ASC )
VAR SpareWon = CALCULATE ( [Won Value], SpareT )
VAR Part1 =
    IF (
        PressNames <> "",
        PressNames & IF ( COUNTROWS ( PressT ) > 1, " are", " is" ) & " stretched",
        "No pillar is stretched"
    )
VAR Part2 =
    IF (
        UnderNames <> "",
        "; " & UnderNames
            & IF ( COUNTROWS ( UnderT ) > 1, " have", " has" )
            & " spare billable capacity"
    )
VAR Part3 =
    IF (
        SpareNames <> "",
        "; " & SpareNames
            & IF ( COUNTROWS ( SpareT ) > 1, " are", " is" )
            & " light now but " & IF ( COUNTROWS ( SpareT ) > 1, "have ", "has " )
            & FORMAT ( SpareWon / 1e6, "$0.0" ) & "M won"
    )
RETURN
    Part1 & Part2 & Part3 & "."
```

### Target Subtitle
```dax
Hours-weighted across pillars
```

### Internal Subtitle
```dax
FORMAT ( [Internal Billable Hours], "0" ) & " hours tagged 'Internal meeting'"
```

### People Subtitle
```dax
Across 4 pillars
```

### Revenue Headline
```dax
VAR LastM = MAX ( BudgetActuals[Month] )
VAR LastVar = CALCULATE ( [Revenue Variance %], FILTER ( ALL ( Dates ), Dates[Date] = LastM ) )
VAR TrendWord = IF ( LastVar < [Revenue Variance %], "slipping", "holding" )
RETURN
    "Revenue is " & FORMAT ( ABS ( [Revenue Variance %] ), "0.0%" )
        & IF ( [Revenue Variance %] < 0, " below", " above" ) & " forecast and " & TrendWord
        & " (" & FORMAT ( LastM, "mmmm" ) & ": " & FORMAT ( LastVar, "+0.0%;-0.0%" ) & "); "
        & FORMAT ( [Stale %], "0%" ) & " of the pipeline is past its close date."
```

### Forecast Subtitle
```dax
"vs " & FORMAT ( [Forecast Revenue] / 1e6, "$0.00" ) & "M forecast"
```

### Latest Month Subtitle
```dax
VAR LastM = MAX ( BudgetActuals[Month] )
VAR LastVar = CALCULATE ( [Revenue Variance %], FILTER ( ALL ( Dates ), Dates[Date] = LastM ) )
RETURN FORMAT ( LastM, "mmmm" ) & ": " & FORMAT ( LastVar, "+0.0%;-0.0%" )
```

### Alignment Headline
```dax
VAR OverT = FILTER ( VALUES ( Priorities[Strategic_Priority] ), [Alignment Index] > 1.2 )
VAR UnderT = FILTER ( VALUES ( Priorities[Strategic_Priority] ), [Alignment Index] < 0.8 )
VAR OverNames = CONCATENATEX ( OverT, Priorities[Strategic_Priority], " and " )
VAR UnderNames = CONCATENATEX ( UnderT, Priorities[Strategic_Priority], " and " )
VAR OverIdx = MAXX ( OverT, [Alignment Index] )
RETURN
    "Effort broadly follows investment"
        & IF ( OverNames <> "", "; " & OverNames & " is over-indexed (" & FORMAT ( OverIdx, "0.00" ) & ")" )
        & IF ( UnderNames <> "", "; " & UnderNames & " is under-indexed" )
        & ". Directional only: " & FORMAT ( [Tag Match Rate], "0%" ) & " of activity tags match their project."
```

### Lowest Priority Subtitle
```dax
VAR LowT = TOPN ( 1, VALUES ( Priorities[Strategic_Priority]), [Alignment Index], ASC )
RETURN CONCATENATEX ( LowT, Priorities[Strategic_Priority] ) & "; band 0.8–1.2"
```

### Tag Subtitle
```dax
FORMAT ( SUM ( Engagements[Tag_Match] ), "0" ) & " of "
    & FORMAT ( SUM ( Engagements[Valid_Project] ), "0" ) & " match – treat as directional"
```

### Completed Subtitle
```dax
On valid projects ( & FORMAT ( SUM ( Engagements[Valid_Project] ), "0" ) & " of " & FORMAT ( COUNTROWS ( Engagements ), "0" ) & ")"
```

### DQ Headline
```dax
FORMAT ( [Data Confidence %], "0%" ) & " of time entries are fully reliable. Fix the billable flag first – it could move utilisation by "
    & FORMAT ( ( [Utilisation %] - [Utilisation excl Internal] ) * 100, "0.0" ) & " points."
```

### Internal Impact Subtitle
```dax
= - & FORMAT ( ( [Utilisation %] - [Utilisation excl Internal] ) * 100, "0.0" ) & " pts of utilisation"
```

### Stale Weighted Subtitle
```dax
FORMAT ( [Stale Pipeline] / 1e6, "$0.00" ) & "M weighted"
```

### Recovered Subtitle
```dax
From email – hours kept
```

### Project Title
```dax
SELECTEDVALUE ( Projects[Project_Name], "Select a project" ) & "  ·  " & SELECTEDVALUE ( Projects[Pillar] ) & "  ·  " & SELECTEDVALUE ( Projects[Project_Status] )
```
