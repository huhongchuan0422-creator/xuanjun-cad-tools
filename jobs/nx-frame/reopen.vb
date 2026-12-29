Option Strict On
Imports System
Imports System.IO
Imports System.Globalization
Imports System.Collections.Generic
Imports NXOpen
Imports NXOpen.UF

Module CheckB561
  Private Function N(s As String) As Double
    Return Double.Parse(s,CultureInfo.InvariantCulture)
  End Function
  Public Sub Main()
    Dim ses As Session = Session.GetSession()
    Dim uf As UFSession = UFSession.GetUFSession()
    Dim folder As String = Path.GetDirectoryName(ses.ExecutingJournal)
    Dim dst As String = Path.Combine(folder,"B561_FIX_R02_REVIEW.prt")
    Dim expected As New Dictionary(Of String,Double())(StringComparer.Ordinal)
    For Each line As String In File.ReadAllLines(Path.Combine(folder,"B561_R02.csv"))
      Dim f As String() = line.Split(","c)
      If f(0)="H" Then Continue For
      Dim val(5) As Double
      For i As Integer = 0 To 2
        Dim a As Double = N(f(2+i))
        If f(0)="B" Then
          val(i)=a
          val(i+3)=a+N(f(5+i))
        Else
          Dim delta As Double = N(f(7+i))*N(f(6))
          Dim radius As Double = If(Math.Abs(N(f(7+i)))>0.5,0.0,N(f(5))/2.0)
          val(i)=Math.Min(a,a+delta)-radius
          val(i+3)=Math.Max(a,a+delta)+radius
        End If
      Next
      expected.Add(f(1),val)
    Next
    Dim total As Integer=expected.Count
    Dim status As PartLoadStatus = Nothing
    Dim wp As Part
    Try
      wp=DirectCast(ses.Parts.OpenBaseDisplay(dst,status),Part)
      If wp Is Nothing OrElse status Is Nothing OrElse status.NumberUnloadedParts<>0 Then Throw New IOException("Not fully loaded.")
    Finally
      If status IsNot Nothing Then status.Dispose()
    End Try
    If wp.PartUnits<>Part.Units.Millimeters Then Throw New Exception("Wrong part units.")
    For Each b As Body In wp.Bodies
      If Not b.IsSolidBody OrElse Not expected.ContainsKey(b.Name) Then Throw New Exception("Unexpected body.")
      Dim mn(2),dirs(2,2),size(2) As Double
      uf.Modl.AskBoundingBoxExact(b.Tag,Tag.Null,mn,dirs,size)
      Dim predicted As Double()=expected(b.Name)
      For i As Integer=0 To 2
        Dim lo As Double=mn(i),hi As Double=mn(i)
        For j As Integer=0 To 2
          If size(j)<=0.0 Then Throw New Exception("Empty body.")
          Dim q As Double=dirs(j,i)*size(j)
          lo+=Math.Min(0.0,q)
          hi+=Math.Max(0.0,q)
        Next
        If Math.Abs(lo-predicted(i))>0.01 OrElse Math.Abs(hi-predicted(3+i))>0.01 Then Throw New Exception("Bounds mismatch: " & b.Name)
      Next
      expected.Remove(b.Name)
    Next
    If total=0 OrElse expected.Count<>0 Then Throw New Exception("Missing bodies.")
    File.WriteAllText(Path.Combine(folder,"reopened.txt"),total.ToString(CultureInfo.InvariantCulture))
  End Sub
End Module
