Option Strict On
Imports System
Imports System.IO
Imports System.Globalization
Imports NXOpen
Imports NXOpen.UF

Module BuildB561
  Private Function Arr(f As String(), i As Integer) As Double()
    Dim v(2) As Double
    For j As Integer = 0 To 2
      v(j) = Double.Parse(f(i+j), CultureInfo.InvariantCulture)
    Next
    Return v
  End Function
  Public Sub Main()
    Dim ses As Session = Session.GetSession()
    Dim uf As UFSession = UFSession.GetUFSession()
    Dim folder As String = Path.GetDirectoryName(ses.ExecutingJournal)
    Dim csv As String = Path.Combine(folder, "B561_R02.csv")
    Dim dst As String = Path.Combine(folder, "B561_FIX_R02_REVIEW.prt")
    If File.Exists(dst) Then Throw New IOException("No overwrite.")
    Dim wp As Part = ses.Parts.NewDisplay(dst, Part.Units.Millimeters)
    Dim ft As Tag = Tag.Null
    Dim bd As Tag = Tag.Null
    Dim last As String = ""
    Dim n As Integer = 0
    For Each line As String In File.ReadAllLines(csv)
      Dim f As String() = line.Split(","c)
      If f(0) = "B" Then
        If f.Length <> 8 Then Throw New InvalidDataException(line)
        uf.Modl.CreateBlock1(FeatureSigns.Nullsign, Arr(f,2), New String() {f(5),f(6),f(7)}, ft)
      ElseIf f(0) = "C" Then
        If f.Length <> 10 Then Throw New InvalidDataException(line)
        uf.Modl.CreateCyl1(FeatureSigns.Nullsign, Arr(f,2), f(6), f(5), Arr(f,7), ft)
      ElseIf f(0) = "H" Then
        If f.Length <> 10 OrElse bd=Tag.Null OrElse f(1)<>last Then Throw New InvalidDataException(line)
        uf.Modl.CreateCylinder(FeatureSigns.Negative, bd, Arr(f,2), f(6), f(5), Arr(f,7), ft)
      Else
        Throw New InvalidDataException("Unknown operation")
      End If
      uf.Modl.AskFeatBody(ft,bd)
      If bd=Tag.Null Then Throw New Exception("Missing body: " & f(1))
      uf.Obj.SetName(bd, f(1))
      last=f(1)
      If f(0)<>"H" Then n+=1
    Next
    Dim actual As Integer = 0
    For Each solid As Body In wp.Bodies
      If Not solid.IsSolidBody Then Throw New Exception("Unexpected sheet body.")
      actual+=1
    Next
    If n=0 OrElse n<>actual Then Throw New Exception("Body count mismatch.")
    wp.ModelingViews.WorkView.Fit()
    Dim saved As PartSaveStatus = wp.Save(BasePart.SaveComponents.[False],BasePart.CloseAfterSave.[False])
    Try
      If saved.NumberUnsavedParts<>0 OrElse saved.NumberUnsavedObjects<>0 Then Throw New IOException("NX reported unsaved data.")
    Finally
      saved.Dispose()
    End Try
    File.WriteAllText(Path.Combine(folder,"created.txt"),n.ToString(CultureInfo.InvariantCulture))
  End Sub
End Module
