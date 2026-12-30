# R41 三套夹具评审记录
仓库 https://github.com/huhongchuan0422-creator/xuanjun-cad-tools
源 6cbfcd278844d4ddd53b390b64ae0528e418b56f
作业 https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/actions/runs/52678875619
归档 https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/tree/2cd613bdd7d12a48236badd47453827ec205c8c6
回退 ec71f6a1970a1c0b2bf0c5e713f26c713ae0670b
- part-R41-ASSEMBLY.stp 27484895 b4796af51a851871329dd863a0783bab8fd091fb070eb58e34a1694ea7593c57
- seat-R41-ASSEMBLY.stp 80769021 67f7bc1622d4dde4a001d375c99c407feb420b286ff21dccb65865bfb254ca9a
- staged-R41-ASSEMBLY.stp 13452559 de5a4c678c29f5f6abc7e1c7b47e53181c2caffee7ee1a1c12f0f206d3bdb5f0
- tube-R41-ASSEMBLY.stp 23936436 05de68de0f5499d929877670ecb89e15daaeb9d96184ee474b699e829ba9dd40
OCCT 四文件重读通过。48个脚座、96根销、98处螺钉核 nominal 几何。2号自制行程限位后开距 A1 32.5 A2 18.5 A3 19.5 S4 30.5 mm，取件 -Y 通过，撤回缺34mm结论。64及71mm候选外框1度采样均无接触。座框S05/S08/S14必须按本方案独立预焊，总焊路径仍有命中。
本地未提交的旧丝杆对照分支螺母配对修改不计入本次结果，气动分支两者相同。
气缸仅简化模型，不能代替亚德客实物。工艺、压力、失压保力、实际扭矩、动态与试焊首件未验。未生产放行，未发群。

## 衡管运动复核
[同版运动报告](https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/blob/2cd613bdd7d12a48236badd47453827ec205c8c6/tube-motion.json) 的状态为 review_interference。4条均发生在参数0，分别来自闭合和抬升起始时近、远端 spindle 与 AIR_PISTON 两对接触。不能按4处实体穿透解释，也不能视为全程无干涉。
[同版运动分组](https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/blob/6cbfcd278844d4ddd53b390b64ae0528e418b56f/jobs/ug10-seat/tubemotion.py#L26-L37) 包含主轴，未包含活塞。10毫米抬升后90度摆动不证明活塞跟随。需要按实际传动连接校核，区分轴向随动和绕轴转动，并核实防脱及失压保持。
[同版热分析](https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/blob/2cd613bdd7d12a48236badd47453827ec205c8c6/thermal.json) 仅针对假设局部条带，不能作为总成焊后变形或试焊验收依据。未向群发送任何生产件。
