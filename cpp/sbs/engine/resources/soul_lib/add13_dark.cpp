// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
// 强化魂印2220，effect_des 116、260、261。https://wiki.biligame.com/seer/精灵:3941
#include "common.h"
#include "../moves_lib/add09_carrier.h"
#include "../add13_drain.h"
#include "../add13_dark.h"
namespace {
using namespace dark13;
constexpr auto ok=EffectResult::kOk;
void zero(BattleContext* c,int s,int n){
    std::vector<int> slots;
    for(int i=0;i<5;i++)if(c->getPet(1-s).skills[i].pp>0)slots.push_back(i);
    while(n-->0&&!slots.empty()){
        int i=choose_soul_range(*c,2220,0,s,1-s,0,int(slots.size())-1);
        g_core->pp_zero_slot(c,1-s,slots[i],s);
        slots.erase(slots.begin()+i);
    }
}
EffectResult start(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,t=1-s;
    auto& p=c->getPet(s);
    const auto& db=p.soulMark.args.owned_int_args;
    if(p.hp*db.at(0)>resolve_pet_max_hp(p)){
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,db.at(1),0,false,
                          EffectScope::ON_STAGE,0,2220);
        p.on_stage_storage[2220]=c->roundCount+db.at(1);
    }
    if(p.on_stage_storage.count(222001))return ok;
    p.on_stage_storage[222001]=1;
    auto watch=[&](EventType type,auto cb){
        c->event_center_.register_watcher(type,s,c->roundCount,0,false,cb,
            WatcherScope::ON_STAGE,c->watcher_valid_id[s],2220);
    };
    watch(EventType::EVENT_ANOMALY_IMMUNED,[s,t](BattleContext* b,const BattleEvent& e){
        auto& st=b->getPet(s).on_stage_storage;
        if(e.target!=s||e.actor!=t||any_int_or(st[2220])<=b->roundCount)return;
        // 375：反弹回程也受免疫，但不扣次数、不会再弹。不能把被挡的
        // 回程作为新的一次原生施加，否则对方的弹控会让两边相互投递。
        if(b->resolve_immunity(t,ImmunityType::ANOMALY,b->currentState,6)
           ||has_mark(b->getPet(t).marks,0))return;
        g_core->apply_anomaly(b,t,6,random_anomaly_duration(),s);
    });
    watch(EventType::EVENT_HIT,[s,t](BattleContext* b,const BattleEvent& e){
        if(e.actor==s&&b->ws.skill_type_view[s]!=static_cast<int>(SkillType::Attribute)){
            int n=count(b->getPet(s),root);
            if(n)g_core->deal_true_damage(b,t,n*80,s);
        }
    });
    watch(EventType::EVENT_OPPONENT_DEFEATED,[s,t](BattleContext* b,const BattleEvent& e){
        if(e.actor!=s||e.target!=t)return;
        auto& me=b->getPet(s);
        auto& bag=me.on_stage_storage;
        if(bag.count(2141)&&any_int_or(bag.at(2141))==b->roundCount)harvest(me);
        bag[222003]=count(me,root);
    });
    watch(EventType::EVENT_ENTER_STAGE,[s,t](BattleContext* b,const BattleEvent& e){
        if(e.actor!=t)return;
        auto& slot=b->getPet(s).on_stage_storage[222003];
        int n=any_int_or(slot);slot=0;
        zero(b,s,n);
    });
    watch(EventType::EVENT_DEATH,[s,t](BattleContext* b,const BattleEvent& e){
        if(e.target!=s||e.actor!=t)return;
        int n=count(b->getPet(t),cause);
        g_core->apply_anomaly(b,t,6,random_anomaly_duration(),s);
        zero(b,s,n);
        for(int i=0;i<n;++i)g_core->apply_anomaly_checked(b,t,23,random_anomaly_duration(),s,20,ChanceSource::SoulMark);
    });
    return ok;
}
EffectResult finish(BattleContext* c,const SoulNodeArgs& a){
    auto& p=c->getPet(a.owner);
    if(p.hp>0&&p.hp*2<resolve_pet_max_hp(p)){
        auto r=g_core->apply_anomaly(c,a.opp,6,random_anomaly_duration(),a.owner);
        if(!anomaly_triggered(r))
            add13::drainPercent(c,a.owner,resolve_pet_max_hp(c->getPet(a.opp))/3);
    }
    return ok;
}
EffectResult growSeed(BattleContext* c,const SoulNodeArgs& a){
    auto& p=c->getPet(a.opp);
    if(!has_mark(p.marks,seed))return ok;
    int n=count(p,seed);
    if(n>=5)g_core->pp_reduce(c,a.opp,1);
    else{
        int i=choose_soul_range(*c,2220,1,a.owner,a.opp,0,4);
        if(p.skills[i].pp>0){
            --p.skills[i].pp;
            c->event_center_.emit(BattleEvent{EventType::EVENT_PP_REDUCED,a.owner,a.opp,1,
                static_cast<int>(c->currentState),-1,false,i});
        }
        add_mark(p.marks,seed,"黑暗之种",n+1);
    }
    return ok;
}
EffectResult growCause(BattleContext* c,const SoulNodeArgs& a){
    auto& p=c->getPet(a.opp);
    int n=count(p,cause);
    if(n>0&&n<5&&p.hp>0){
        bool paid[5];
        for(int i=0;i<5;++i)paid[i]=p.skills[i].pp>0;
        g_core->pp_reduce(c,a.opp,1);
        if(c->on_stage[a.owner]==a.host_slot&&c->getPet(a.owner).hp>0)
            for(int i=0;i<5;++i)if(paid[i])g_core->pp_restore_points(c,a.owner,i,1);
        add_mark(p.marks,cause,"晦暗之因",++n);
        if(n==5)healPenalty(c,a.opp,true);
    }
    return ok;
}
EffectResult resume(BattleContext* c,const SoulNodeArgs& a){
    healPenalty(c,a.opp,count(c->getPet(a.opp),cause)==5);
    return ok;
}
EffectResult wire(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,t=1-s;
    auto& host=c->seerRobot[s].elfPets[a.host_slot];
    if(host.soulmark_storage.count(222004))return ok;
    host.soulmark_storage[222004]=1;
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
        [s,t](BattleContext* b,const BattleEvent& e){
            if(e.actor==s||e.actor==t)
                for(auto& pet:b->seerRobot[t].elfPets)remove_mark(pet.marks,seed);
        },WatcherScope::TEAM);
    return ok;
}
}
// Skill marks and their end ticks are shared with the upgrade. Both
// directions of a KO must observe the mark before replacement clears it.
namespace {
EffectResult old_dark_entry(BattleContext* c, const SoulNodeArgs& n) {
    const int s=n.owner;
    const auto watch=[&](EventType kind,auto fn) {
        c->event_center_.register_watcher(kind,s,c->roundCount,0,false,fn,
            WatcherScope::ON_STAGE,c->watcher_valid_id[s],1539,BattleCallbackCopy::Audited);
    };
    watch(EventType::EVENT_OPPONENT_DEFEATED,[s](BattleContext* b,const BattleEvent& e) {
        if (e.actor != s || e.target != 1-s || !has_mark(b->getPet(1-s).marks,dark13::seed)) return;
        b->getPet(s).on_stage_storage[153901] = 1;
    });
    watch(EventType::EVENT_DEATH,[s](BattleContext* b,const BattleEvent& e) {
        if (e.target != s || e.actor != 1-s || e.slot != b->on_stage[s] ||
            b->getPet(1-s).hp <= 0 || !has_mark(b->getPet(1-s).marks,dark13::seed)) return;
        g_core->apply_anomaly_checked(b,1-s,6,random_anomaly_duration(),s,
            b->getPet(s).soulMark.args.owned_int_args.at(5),ChanceSource::SoulMark);
    });
    watch(EventType::EVENT_ENTER_STAGE,[s](BattleContext* b,const BattleEvent& e) {
        if (e.actor != 1-s || b->getPet(s).hp <= 0 || !b->getPet(s).on_stage_storage.erase(153901)) return;
        zero(b,s,b->getPet(s).soulMark.args.owned_int_args.at(4));
    });
    return ok;
}
EffectResult old_dark_end(BattleContext* c, const SoulNodeArgs& n) {
    const int s=n.owner, t=1-s;
    auto& p=c->getPet(s);
    if (p.hp <= 0 || any_int_or(p.on_stage_storage[153902],-1)==c->roundCount) return ok;
    p.on_stage_storage[153902]=c->roundCount;
    const auto& a=p.soulMark.args.owned_int_args;
    const int maximum=resolve_pet_max_hp(p);
    if (p.hp*a.at(0)<maximum && c->getPet(t).hp>0) {
        if (!anomaly_triggered(g_core->apply_anomaly_checked(c,t,6,random_anomaly_duration(),s,
                a.at(1),ChanceSource::SoulMark))) g_core->drain_hp(c,s,t,a.at(2));
    } else if (p.hp*a.at(0)>maximum) {
        const int count=a.at(3), first=c->round_effect_start_round(s,count);
        c->rule_center_.grant_immune(s,int(ImmunityType::ANOMALY),coverage_all(),0,
            count,first,1539,false,EffectScope::ON_STAGE,c->on_stage[s],0,1539);
        c->rule_center_.grant_reflect(s,c->on_stage[s],1539,s,count,EffectScope::ON_STAGE,0,first);
    }
    return ok;
}
}
SOUL_PROGRAM(1539,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&wire,false,true,SoulScope::ROSTER,true),
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&old_dark_entry,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_END,&old_dark_end,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_DEFEAT_STATUS,&old_dark_end,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END,&growSeed,false,false,SoulScope::STAGE,true)
})
SOUL_PROGRAM(2220,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&wire,false,true,SoulScope::ROSTER,true),
    SOUL_NODE(State::BATTLE_ROUND_START,&start,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_START,&resume,false,false,SoulScope::ROSTER,true),
    SOUL_NODE(State::BATTLE_ROUND_END,&finish,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END,&growSeed,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_OLD_ROUND_END_2,&growCause,false,false,SoulScope::ROSTER,true)
})
