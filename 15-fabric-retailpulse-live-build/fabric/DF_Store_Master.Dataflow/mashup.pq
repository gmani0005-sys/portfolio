[StagingDefinition = [Kind = "FastCopy"]]
section Section1;
[DataDestinations = {[Definition = [Kind = "Reference", QueryName = "stores_DataDestination", IsNewTarget = true], Settings = [Kind = "Manual", AllowCreation = true, ColumnSettings = [Mappings = {[SourceColumnName = "store_id", DestinationColumnName = "store_id"], [SourceColumnName = "store_name", DestinationColumnName = "store_name"], [SourceColumnName = "region", DestinationColumnName = "region"], [SourceColumnName = "city", DestinationColumnName = "city"], [SourceColumnName = "opened_on", DestinationColumnName = "opened_on"], [SourceColumnName = "region_manager_email", DestinationColumnName = "region_manager_email"]}], DynamicSchema = true, UpdateMethod = [Kind = "Replace"], TypeSettings = [Kind = "Table"]]]}]
shared stores = let
  Source = Lakehouse.Contents([HierarchicalNavigation = null, EnableVorder = true, OutputMetadataRefresh = true]),
  #"Navigation 1" = Source{[workspaceId = "431566e6-9108-4966-8063-e7fd251007da"]}[Data],
  #"Navigation 2" = #"Navigation 1"{[lakehouseId = "57446d38-e413-402c-ab1f-dd34a17ccabd"]}[Data],
  #"Navigation 3" = #"Navigation 2"{[Id = "Files", ItemKind = "Folder"]}[Data],
  #"Navigation 4" = #"Navigation 3"{[Name = "erp"]}[Content],
  #"Navigation 5" = #"Navigation 4"{[Name = "stores"]}[Content],
  Navigation = #"Navigation 5"{[Name = "stores.csv"]}[Content],
  #"Imported CSV" = Csv.Document(Navigation, [Delimiter = ",", Columns = 5, QuoteStyle = QuoteStyle.None]),
  #"Promoted headers" = Table.PromoteHeaders(#"Imported CSV", [PromoteAllScalars = true]),
  #"Changed column type" = Table.TransformColumnTypes(#"Promoted headers", {{"store_id", type text}, {"store_name", type text}, {"region", type text}, {"city", type text}, {"opened_on", type date}}),
  #"Added custom" = Table.TransformColumnTypes(Table.AddColumn(#"Changed column type", "region_manager_email", each Text.Lower([region]) & ".manager@pulsemart.test"), {{"region_manager_email", type text}})
in
  #"Added custom";
shared stores_DataDestination = let
  Pattern = Lakehouse.Contents([HierarchicalNavigation = true, EnableVorder = true, OutputMetadataRefresh = true, CreateNavigationProperties = false, EnableFolding = false]),
  Navigation_1 = Pattern{[workspaceId = "431566e6-9108-4966-8063-e7fd251007da"]}[Data],
  Navigation_2 = Navigation_1{[lakehouseId = "97237340-8483-4ead-a661-dc92a1dccc9d"]}[Data],
  Navigation_3 = Navigation_2{[Id = "silver", ItemKind = "Schema"]}[Data],
  TableNavigation = Navigation_3{[Id = "stores", ItemKind = "Table"]}?[Data]?
in
  TableNavigation;
