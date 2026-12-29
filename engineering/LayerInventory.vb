Option Strict On
Imports System
Imports System.IO
Imports System.Text
Imports System.Collections.Generic
Imports System.Globalization
Imports NXOpen
Imports NXOpen.UF

' NX journal for a licensed session only. Read the supplied part; never update or save it.
Module Inventory2
    Private ReadOnly uf As UFSession = UFSession.GetUFSession()
    Private ReadOnly seen As New HashSet(Of NXOpen.Tag)
    Private ReadOnly records As New List(Of String)
    Private issues As Integer = 0
    Private Function Cell(s As String) As String
        If s Is Nothing Then Return ""
        Return s.Replace(vbTab," ").Replace(vbCr," ").Replace(vbLf," ")
    End Function
    Private Function F(n As Double) As String
        Return n.ToString("G17",CultureInfo.InvariantCulture)
    End Function
    Private Sub Issue(source As String, e As Exception)
        issues+=1
        records.Add("UNRESOLVED" & vbTab & Cell(source) & vbTab & Cell(e.Message))
    End Sub
    Private Sub Emit(k As Integer, parent As String, obj As NXObject)
        If obj Is Nothing Then
            issues+=1
            records.Add("UNRESOLVED" & vbTab & parent & vbTab & "no object")
            Return
        End If
        Dim key As String = obj.Tag.ToString()
        records.Add("LINK" & vbTab & k.ToString() & vbTab & Cell(parent) & vbTab & key)
        If Not seen.Add(obj.Tag) Then Return
        Try
            Dim disp As DisplayableObject=TryCast(obj,DisplayableObject)
            Dim layer As String="", blank As String=""
            If disp IsNot Nothing Then
                layer=disp.Layer.ToString()
                blank=disp.IsBlanked.ToString()
            End If
            Dim kind As Integer, subkind As Integer
            uf.Obj.AskTypeAndSubtype(obj.Tag,kind,subkind)
            Dim detail As String=""
            If TypeOf obj Is Body Then
                Dim b As Body=DirectCast(obj,Body)
                detail=If(b.IsSolidBody,"SOLID","SHEET") & " faces=" & b.GetFaces().Length.ToString() & " edges=" & b.GetEdges().Length.ToString()
            ElseIf TypeOf obj Is Curve Then
                Dim cv As Curve=DirectCast(obj,Curve)
                detail="curve length=" & F(cv.GetLength()) & " ref=" & cv.IsReference.ToString()
            ElseIf TypeOf obj Is NXOpen.Assemblies.Component Then
                detail="COMPONENT: resolve occurrence transform before analysis"
            End If
            records.Add(String.Join(vbTab, New String() {"OBJECT",key,layer,blank,obj.GetType().FullName,kind.ToString(),subkind.ToString(),Cell(obj.JournalIdentifier),Cell(detail)}))
            If TypeOf obj Is Body OrElse TypeOf obj Is Curve Then
                Dim corner(2),axis(2,2),width(2) As Double
                uf.Modl.AskBoundingBoxExact(obj.Tag,Tag.Null,corner,axis,width)
                records.Add(String.Join(vbTab,New String() {"BOX",key,F(corner(0)),F(corner(1)),F(corner(2)),F(width(0)),F(width(1)),F(width(2))}))
            End If
            If TypeOf obj Is Sketch Then
                For Each member As NXObject In DirectCast(obj,Sketch).GetAllGeometry()
                    Emit(k,key,member)
                Next
            ElseIf TypeOf obj Is NXOpen.Features.Feature Then
                Dim ft As NXOpen.Features.Feature=DirectCast(obj,NXOpen.Features.Feature)
                If ft.Suppressed Then
                    records.Add("SUPPRESSED" & vbTab & key)
                Else
                    For Each member As NXObject In ft.GetEntities()
                        Emit(k,key,member)
                    Next
                End If
            ElseIf kind=NXOpen.UF.UFConstants.UF_group_type Then
                Dim members As Tag()=Nothing
                Dim count As Integer=0
                uf.Group.AskGroupData(obj.Tag,members,count)
                For i As Integer=0 To count-1
                    Emit(k,key,TryCast(NXOpen.Utilities.NXObjectManager.Get(members(i)),NXObject))
                Next
            End If
        Catch ex As Exception
            Issue(key,ex)
        End Try
    End Sub
    Private Sub Occurrence(c As NXOpen.Assemblies.Component, parent As String)
        If c Is Nothing Then Return
        Dim id As String=parent & "/" & c.Tag.ToString()
        Try
            For Each child As NXOpen.Assemblies.Component In c.GetChildren()
                Emit(-1,id,child)
                Occurrence(child,id)
            Next
        Catch ex As Exception
            Issue(id,ex)
        End Try
    End Sub
    Public Sub Main()
        Dim s As Session=Session.GetSession()
        Dim wp As Part=s.Parts.Work
        If wp Is Nothing OrElse Not wp.IsFullyLoaded Then Throw New InvalidOperationException("Use the fully loaded source work part.")
        Dim leaf As String=Path.GetFileNameWithoutExtension(wp.FullPath)
        If leaf<>"2" AndAlso leaf<>"2-reference" AndAlso leaf<>"2参考夹具数据" Then Throw New InvalidOperationException("Wrong source.")
        Dim target As String=Path.Combine(Path.GetDirectoryName(s.ExecutingJournal),leaf & "-inventory.tsv")
        If File.Exists(target) Then Throw New IOException("Existing output; preserve the prior report.")
        records.Add("UNITS" & vbTab & wp.PartUnits.ToString())
        For k As Integer=1 To 256
            Try
                Dim objs As NXObject()=wp.Layers.GetAllObjectsOnLayer(k)
                If objs.Length>0 OrElse (k>=2 AndAlso k<=7) Then records.Add("LAYER" & vbTab & k.ToString() & vbTab & objs.Length.ToString())
                For Each item As NXObject In objs
                    Emit(k,"DIRECT",item)
                Next
            Catch ex As Exception
                Issue("Layer " & k.ToString(),ex)
            End Try
        Next
        For Each b As Body In wp.Bodies
            Emit(b.Layer,"BODIES",b)
        Next
        For Each cv As Curve In wp.Curves
            Emit(cv.Layer,"CURVES",cv)
        Next
        For Each sk As Sketch In wp.Sketches
            Emit(-1,"SKETCHES",sk)
        Next
        For Each ft As NXOpen.Features.Feature In wp.Features
            Emit(-1,"FEATURES",ft)
        Next
        Occurrence(wp.ComponentAssembly.RootComponent,"ROOT")
        records.Add("DIAGNOSTIC_ONLY" & vbTab & "unresolved=" & issues.ToString() & vbTab & "objects=" & seen.Count.ToString())
        File.WriteAllLines(target,records.ToArray(),New UTF8Encoding(False))
    End Sub
End Module
